"""Phase 5 configuration and read-only presentation helpers (no storage/import side effects)."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import ipaddress
import re

# Match server.RECEIPT_RS/US; record-separator U+001E is split by splitlines().
RS, US = '\x01', '\x02'


def product_unit(value):
    """A display/snapshot default, never a bulk product migration."""
    if value is not None and not isinstance(value, str):
        raise ValueError('الوحدة يجب أن تكون نصًا')
    text = str(value or '').strip()
    if len(text) > 24 or any(ord(ch) < 32 or 127 <= ord(ch) <= 159 for ch in text):
        raise ValueError('الوحدة يجب ألا تتجاوز 24 محرفًا ودون محارف تحكم')
    return text or 'قطعة'


def snapshot_unit(value):
    """Bad preexisting metadata must not block an otherwise valid sale."""
    try:
        return product_unit(value)
    except ValueError:
        return 'قطعة'


def _label(value, field, limit=160):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value):
        raise ValueError('قيمة غير صالحة: ' + field)
    return value.strip()


def validate_routing(raw, stations):
    if not isinstance(raw, dict) or not isinstance(raw.get('profiles'), list) or len(raw['profiles']) > 20:
        raise ValueError('ملفات الطابعات يجب أن تكون قائمة بحد أقصى 20 طابعة')
    profiles, ids, names = [], set(), set()
    for item in raw['profiles']:
        if not isinstance(item, dict):
            raise ValueError('ملف طابعة غير صالح')
        pid = _label(item.get('id'), 'معرّف الطابعة', 40)
        if not re.fullmatch(r'[A-Za-z0-9_-]+', pid) or pid in ids:
            raise ValueError('معرّف الطابعة مكرر أو غير صالح')
        name = _label(item.get('name'), 'اسم الطابعة', 80)
        if name.casefold() in names:
            raise ValueError('اسم الطابعة مكرر')
        width = item.get('paper_width')
        if type(width) is not int and width != 'A4' or width not in (50, 80, 'A4'):
            raise ValueError('عرض الورق يجب أن يكون 50 أو 80 أو A4')
        connection = item.get('connection')
        if connection not in ('usb', 'windows', 'network'):
            raise ValueError('الاتصال يجب أن يكون USB أو شبكة أو اسم طابعة Windows')
        profile = {'id': pid, 'name': name, 'paper_width': width, 'connection': connection}
        if connection == 'network':
            host = _label(item.get('host'), 'عنوان IP', 64)
            try:
                address = ipaddress.ip_address(host)
                if address.is_unspecified or address.is_multicast:
                    raise ValueError()
            except ValueError:
                raise ValueError('عنوان IP للطابعة غير صالح') from None
            port = item.get('port', 9100)
            if type(port) is not int or not 1 <= port <= 65535:
                raise ValueError('منفذ الطابعة يجب أن يكون بين 1 و65535')
            if width == 'A4':
                raise ValueError('A4 يتطلب تعريف Windows؛ أضف طابعة الشبكة في Windows ثم اختر اسمها')
            profile.update(host=host, port=port)
        else:
            # USB uses the installed Windows queue, not untrusted device paths.
            profile['printer_name'] = _label(item.get('printer_name'), 'اسم الطابعة في Windows')
        profiles.append(profile)
        ids.add(pid)
        names.add(name.casefold())
    result = {'profiles': profiles}
    for key in ('invoice_printer_id', 'report_printer_id'):
        value = raw.get(key, '')
        if profiles and (not isinstance(value, str) or value not in ids) or not profiles and value not in ('', None):
            raise ValueError('اختر طابعة افتراضية صالحة للفواتير والتقارير')
        result[key] = value or ''
    routes = raw.get('station_printers', {})
    if not isinstance(routes, dict) or any(key not in stations or not isinstance(value, str) or value not in ids for key, value in routes.items()):
        raise ValueError('ربط قسم المطبخ يشير إلى قسم أو طابعة غير صالحة')
    result['station_printers'] = dict(routes)
    return result


def routing_enabled(data):
    return bool(data.get('settings', {}).get('printer_routing', {}).get('profiles'))


def selected_printer(data, purpose='invoice', profile_id=None):
    settings = data.get('settings', {})
    legacy = dict(settings.get('printer', {}) or {})
    routing = settings.get('printer_routing', {}) or {}
    if not routing.get('profiles'):
        return legacy
    pid = profile_id if profile_id is not None else routing.get(purpose + '_printer_id')
    profile = next((p for p in routing['profiles'] if p.get('id') == pid), None)
    if profile is None:
        return None
    legacy.update(paper_width=profile['paper_width'], profile_id=profile['id'], profile_name=profile['name'],
                  connection_mode='network' if profile['connection'] == 'network' else 'windows',
                  printer_name=profile.get('printer_name', ''), network_host=profile.get('host', ''),
                  network_port=profile.get('port', 9100))
    return legacy


def target_name(printer):
    if not printer:
        return ''
    if printer.get('connection_mode') == 'network':
        return str(printer.get('network_host', '')) + ':' + str(printer.get('network_port', 9100))
    return str(printer.get('printer_name', ''))


def item_details(orders):
    """Group persisted sale snapshots by name/unit/price; never consult today's menu."""
    grouped = {}
    for order in orders:
        for item in order.get('items', []) or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get('name') or item.get('product_name') or '').strip()
            try:
                qty = Decimal(str(item.get('quantity', item.get('qty', 1)) or 0))
                if not name or not qty.is_finite() or qty <= 0:
                    continue
            except (InvalidOperation, ValueError, TypeError):
                continue
            try:
                unit = product_unit(item.get('unit'))
            except ValueError:
                unit = 'قطعة'
            try:
                price = Decimal(str(item.get('price', item.get('unit_price'))))
                if not price.is_finite() or price < 0:
                    price = None
            except (InvalidOperation, ValueError, TypeError):
                price = None
            key = (name, unit, price)
            grouped[key] = grouped.get(key, Decimal('0')) + qty
    rows = []
    for (name, unit, price), qty in sorted(grouped.items(), key=lambda pair: (pair[0][0].casefold(), pair[0][1], str(pair[0][2]))):
        rows.append({'name': name, 'unit': unit, 'quantity': float(qty),
                     'unit_price': float(price) if price is not None else None,
                     'total': float((price * qty).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)) if price is not None else None})
    return rows


def number(value):
    if value is None:
        return '—'
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            return '—'
        return format(amount, ',.2f').rstrip('0').rstrip('.')
    except (InvalidOperation, ValueError, TypeError):
        return '—'


def command(*parts):
    return RS + US.join(str(part).replace('\n', ' ').replace('\r', ' ').replace(RS, '').replace(US, '') for part in parts)


def detail_commands(rows, width):
    lines = [command('C', 'تفاصيل الأصناف — قبل الخصم والتسوية'), command('C', 'الكمية والوحدة | سعر الوحدة | الإجمالي')]
    if width != 50:
        lines.append(command('ROW', 1, '40,20,20,20', 'r,c,c,c', 1, 'الصنف', 'الكمية', 'السعر', 'القيمة بعد الخصم'))
    for item in rows:
        qty_unit = number(item['quantity']) + ' ' + item['unit']
        if width == 50:
            lines.append(command('ROW', 0, '100', 'r', 0, item['name']))
            lines.append(command('ROW', 1, '34,33,33', 'r,c,c', 0, qty_unit, number(item['unit_price']), number(item['total'])))
        else:
            lines.append(command('ROW', 1, '40,20,20,20', 'r,c,c,c', 0, item['name'], qty_unit, number(item['unit_price']), number(item['total'])))
    return lines


def enriched_document(data, report, ticket_type, width, daily_renderer, closing_renderer):
    """Keep legacy totals/renderers, inserting details only in the explicit v2 layer."""
    if ticket_type == 'daily_report_v2':
        legacy = daily_renderer(data, report).splitlines()
        # Replace only legacy quantity/name lines, retaining header + every original total.
        return '\n'.join(legacy[:2] + detail_commands(report.get('item_details', []), width) + legacy[2 + len(report.get('items', [])):])
    legacy = closing_renderer(data, report).splitlines()
    return '\n'.join(legacy[:2] + detail_commands(report.get('item_details', []), width) + legacy[2:])
