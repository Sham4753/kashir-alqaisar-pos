/* Optional phase-5 routing. Legacy single-printer settings remain separate. */
(() => {
    'use strict';
    const root = document.getElementById('printerProfiles');
    if (!root) return;
    let routing = {profiles: [], invoice_printer_id: '', report_printer_id: '', station_printers: {}};
    let stations = {};
    const status = document.createElement('p');
    status.setAttribute('role', 'status');
    const profiles = document.createElement('div');
    const defaults = document.createElement('div');
    const toolbar = document.createElement('div');
    const button = (text, action) => {
        const el = document.createElement('button');
        el.type = 'button'; el.textContent = text;
        el.className = 'border rounded-lg px-3 py-2 m-1 font-bold';
        el.addEventListener('click', action);
        return el;
    };
    function field(parent, label, value, onChange, choices) {
        const wrapper = document.createElement('label');
        wrapper.className = 'block my-2';
        const caption = document.createElement('span'); caption.textContent = label; wrapper.append(caption);
        const input = document.createElement(choices ? 'select' : 'input');
        input.className = 'block w-full border rounded-lg px-3 py-2';
        if (choices) choices.forEach(([v, text]) => {
            const option = document.createElement('option'); option.value = v; option.textContent = text; input.append(option);
        });
        else input.maxLength = 160;
        input.value = value ?? '';
        input.addEventListener('change', () => onChange(input.value));
        wrapper.append(input); parent.append(wrapper); return input;
    }
    function drawDefaults() {
        defaults.replaceChildren();
        const choices = [['', 'اختر طابعة (القديم عند خلو القائمة)'], ...routing.profiles.map(p => [p.id, p.name])];
        field(defaults, 'الطابعة الافتراضية للفواتير ولتحويل المطبخ عند الفشل', routing.invoice_printer_id,
            v => { routing.invoice_printer_id = v; }, choices);
        field(defaults, 'الطابعة الافتراضية للتقارير', routing.report_printer_id,
            v => { routing.report_printer_id = v; }, choices);
        Object.entries(stations).forEach(([station, label]) => {
            field(defaults, 'طابعة ' + label, routing.station_printers[station] || '', v => {
                if (v) routing.station_printers[station] = v; else delete routing.station_printers[station];
            }, [['', 'غير مربوط — تحويل للافتراضية مع تنبيه'], ...choices.slice(1)]);
        });
    }
    function draw() {
        profiles.replaceChildren();
        routing.profiles.forEach(profile => {
            const card = document.createElement('fieldset');
            card.className = 'border rounded-xl p-3 my-3';
            const legend = document.createElement('legend'); legend.textContent = profile.name; card.append(legend);
            field(card, 'اسم الملف', profile.name, v => { profile.name = v; legend.textContent = v; drawDefaults(); });
            field(card, 'عرض الورق', profile.paper_width, v => { profile.paper_width = v === 'A4' ? v : Number(v); },
                [['50', '50mm — اسم ثم الكمية والسعر والإجمالي'], ['80', '80mm — صف مع التفاف الاسم'], ['A4', 'A4 — جدول عبر تعريف Windows']]);
            field(card, 'الاتصال', profile.connection, v => { profile.connection = v; draw(); },
                [['usb', 'USB (اسم الطابعة المثبتة في Windows)'], ['windows', 'اسم طابعة Windows'], ['network', 'شبكة IP:port (ESC/POS)']]);
            if (profile.connection === 'network') {
                const host = field(card, 'عنوان IP', profile.host || '', v => { profile.host = v.trim(); }); host.dir = 'ltr';
                const port = field(card, 'المنفذ', profile.port ?? 9100, v => { profile.port = Number(v); });
                port.type = 'number'; port.min = '1'; port.max = '65535';
            } else field(card, 'الاسم كما يظهر في Windows (يمكن اكتشافه أدناه)', profile.printer_name || '', v => { profile.printer_name = v; });
            card.append(button('اختبار الملف المحفوظ', async () => {
                status.textContent = 'جار إرسال اختبار الطباعة للملف المحفوظ…';
                try {
                    const res = await fetch('/api/printer/profiles/' + encodeURIComponent(profile.id) + '/test', {method: 'POST'});
                    const body = await res.json(); status.textContent = body.message || body.error || 'تعذر الاختبار';
                } catch (_) { status.textContent = 'تعذر الاتصال بالخادم'; }
            }));
            card.append(button('حذف الملف', () => {
                routing.profiles = routing.profiles.filter(p => p.id !== profile.id);
                for (const key of ['invoice_printer_id', 'report_printer_id']) if (routing[key] === profile.id) routing[key] = '';
                Object.keys(routing.station_printers).forEach(s => { if (routing.station_printers[s] === profile.id) delete routing.station_printers[s]; });
                draw();
            }));
            profiles.append(card);
        });
        drawDefaults();
    }
    toolbar.append(button('إضافة طابعة', () => {
        if (routing.profiles.length >= 20) { status.textContent = 'الحد الأقصى 20 طابعة'; return; }
        const id = 'p_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 7);
        routing.profiles.push({id, name: 'طابعة ' + (routing.profiles.length + 1), paper_width: 80, connection: 'usb', printer_name: ''});
        if (routing.profiles.length === 1) routing.invoice_printer_id = routing.report_printer_id = id;
        draw();
    }));
    const save = button('حفظ ملفات الطابعات والربط', async () => {
        save.disabled = true;
        try {
            const res = await fetch('/api/printer/profiles', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(routing)});
            const body = await res.json();
            if (!res.ok || !body.ok) throw new Error(body.error || 'تعذر حفظ ملفات الطابعات');
            routing = body.routing; draw(); status.textContent = 'حُفظت ملفات الطابعات والربط. اختبر كل ملف على الجهاز.';
        } catch (error) { status.textContent = error.message || 'تعذر الاتصال بالخادم'; }
        finally { save.disabled = false; }
    });
    toolbar.append(save);
    root.append(profiles, defaults, toolbar, status);
    save.disabled = true;
    fetch('/api/printer/profiles').then(async res => {
        const body = await res.json(); if (!res.ok || !body.ok) throw new Error(body.error || 'تعذر تحميل الطابعات');
        routing = body.routing; stations = body.stations; draw(); save.disabled = false;
    }).catch(error => { status.textContent = error.message; });
})();
