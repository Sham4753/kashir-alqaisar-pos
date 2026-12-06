"""Printer dispatch orchestration; never changes a sale or accounting record."""
from copy import deepcopy
from printer_profiles import selected_printer, routing_enabled, target_name


def windows_unavailable(status):
    if status is None:
        return True
    try:
        state = int(status.get('printer_state') or 0)
    except (TypeError, ValueError):
        state = 0
    error_bits = 1 | 2 | 4 | 8 | 16 | 64 | 128 | 2048 | 4096 | 262144 | 1048576 | 4194304
    return bool(status.get('work_offline') or state & error_bits
                or str(status.get('status', '')).lower() in {'offline', 'error', 'paused', 'stopped', 'unavailable', 'disconnected'}
                or status.get('status_code') in {6, 7})


def dispatch_routed_job(job, dispatch, station_labels, windows_status=None):
    data, order, ticket_type, log_id = job
    purpose = 'report' if ticket_type in {'daily_report', 'closing_count', 'daily_report_v2', 'closing_count_v2'} else 'invoice'
    default = selected_printer(data, purpose)
    status_cache = None

    def send(printer, document):
        nonlocal status_cache
        if not printer:
            return {'ok': False, 'status': 'not_configured', 'message': 'لم تحدد طابعة صالحة'}
        snapshot = dict(data, settings={**data.get('settings', {}), 'printer': dict(printer)})
        try:
            if ticket_type == 'kitchen' and routing_enabled(data) and printer.get('connection_mode') != 'network' and windows_status:
                if status_cache is None:
                    status_cache = windows_status()
                # A populated inventory is authoritative for a removed queue or
                # a reported offline/error device. An unavailable status provider
                # is not proof of connectivity; the actual spooler may still fail.
                status = next((row for row in status_cache if row.get('name') == printer.get('printer_name')), None)
                if status_cache and windows_unavailable(status):
                    return {'ok': False, 'status': 'disconnected', 'message': 'طابعة القسم غير متصلة أو غير مثبتة في Windows'}
            return dispatch((snapshot, document, ticket_type, log_id))
        except Exception as exc:
            return {'ok': False, 'status': 'failed', 'message': str(exc)[:220] or 'تعذر إرسال أمر الطباعة'}

    if ticket_type != 'kitchen' or not routing_enabled(data):
        return send(default, order)
    routing = data['settings']['printer_routing']
    groups = {}
    for item in order.get('items', []):
        station = str(item.get('kitchen_station') or 'main')
        groups.setdefault(station, []).append(item)
    events, successful = [], True
    for station, items in groups.items():
        name = station_labels.get(station, station)
        document = dict(order, items=deepcopy(items), kitchen_station_label=name)
        pid = routing.get('station_printers', {}).get(station)
        primary = selected_printer(data, profile_id=pid) if pid else None
        result = send(primary, document) if primary else {'ok': False, 'status': 'not_configured', 'message': 'لم تربط طابعة للقسم'}
        event = {'station': station, 'station_name': name, 'requested_profile_id': pid or '',
                 'primary_printer': target_name(primary), 'primary_status': result.get('status', 'failed')}
        if not result.get('ok'):
            warning = 'تعذر طباعة القسم ' + name
            document['kitchen_print_warning'] = warning
            event.update(fallback=True, warning=warning, primary_error=result.get('message', ''), fallback_printer=target_name(default))
            result = send(default, document)
            event['fallback_status'] = result.get('status', 'failed')
        else:
            event['fallback'] = False
        event.update(status=result.get('status', 'failed'), message=result.get('message', ''))
        successful = successful and bool(result.get('ok'))
        events.append(event)
    warnings = [event['warning'] for event in events if event.get('fallback')]
    return {'ok': successful, 'status': 'submitted' if successful else 'failed',
            'message': '؛ '.join(warnings) or ('تم إرسال تذاكر الأقسام' if successful else 'تعذر إرسال تذاكر الأقسام'),
            'routing_events': events}
