// Reset all brew form fields to blank
function resetBrewForm() {
    const allFields = [
        'roaster', 'bean_name', 'bean_origin', 'bean_process', 'roast_date',
        'roast_level', 'bean_amount_grams', 'grind_setting', 'grind_suggestion_um', 'grinder',
        'bloom_time_seconds', 'bloom_water_ml', 'bloom_pour_time_seconds',
        'first_pour_grams', 'first_pour_time_seconds',
        'second_pour_grams', 'second_pour_time_seconds',
        'final_pour_grams', 'final_pour_time_seconds', 'pour_method',
        'water_amount_ml',
        'brew_method', 'brew_device', 'water_filter_type', 'altitude_ft',
    ];
    allFields.forEach(name => {
        const el = document.querySelector(`[name="${name}"]`);
        if (el) el.value = '';
    });
    // Blank is "no grinder", not "start over" — go back to the default grinder.
    // A template that names its own grinder overwrites this when it loads.
    const grinderEl = document.querySelector('select[name="grinder"]');
    if (grinderEl && grinderEl.dataset.default) setFieldValue(grinderEl, grinderEl.dataset.default);
    const btEl = document.querySelector('[name="brew_time_seconds"]');
    if (btEl) btEl.value = '';
    const notesEl = document.querySelector('[name="notes"]');
    if (notesEl) notesEl.value = '';
    const tempInput = document.getElementById('water-temp-input');
    if (tempInput) tempInput.value = '';
    toggleTemp('F');
    document.querySelectorAll('[name="flavor_notes_expected"]').forEach(cb => cb.checked = false);
    enforceCheckboxLimit(4);
    const tplIdEl = document.querySelector('[name="template_id"]');
    if (tplIdEl) tplIdEl.value = '';
    showTemplateProductLink(null);
    captureDoseBaseline();
    syncMethodToDevice();
}

// Pre-tick "first brew" for a template nothing has been brewed from yet.
// A manual click marks the box as touched and we stop guessing for the rest
// of the form session.
function applyFirstBrewHint(selectEl) {
    const cb = document.getElementById('first-brew-checkbox');
    if (!cb || cb.dataset.touched) return;
    const opt = selectEl && selectEl.selectedOptions[0];
    cb.checked = !!(selectEl && selectEl.value && opt && opt.dataset.firstBrew === '1');
}

// Assigning to a <select> whose options don't include the value silently leaves it
// blank — the browser has nothing to select — and the blank is what gets saved. That
// is how an Onyx "Thermal-Shock" process vanished on its way from template to brew.
// Carry the value in as its own option rather than dropping it.
function setFieldValue(el, value) {
    if (el.tagName === 'SELECT' && value !== '' &&
        !Array.from(el.options).some(o => o.value === value)) {
        el.add(new Option(value, value));
    }
    el.value = value;
}

// A device implies its method (a V60 is a pour over), so the device sets the method
// and locks it: one field to fill, and no way to log a V60 as an espresso. Each device
// option carries its method in data-method, worked out server-side from brew history.
// A device with nothing to go on (just added, never brewed) leaves the method open,
// and so does clearing the device. To change the method, change the device.
//
// A disabled <select> isn't submitted, so while locked a hidden input carries the
// method under the same name; it's disabled again when the lock comes off.
function syncMethodToDevice(deviceEl) {
    deviceEl = deviceEl || document.querySelector('select[name="brew_device"]');
    const methodEl = document.querySelector('select[name="brew_method"]');
    if (!deviceEl || !methodEl) return;
    const opt = deviceEl.selectedOptions[0];
    const method = deviceEl.value && opt ? opt.dataset.method : '';
    const group = methodEl.closest('.form-group');

    let carrier = document.getElementById('brew-method-locked');
    if (!carrier) {
        carrier = document.createElement('input');
        carrier.type = 'hidden';
        carrier.name = 'brew_method';
        carrier.id = 'brew-method-locked';
        carrier.disabled = true;
        methodEl.after(carrier);
    }
    let hint = document.getElementById('brew-method-lock-hint');
    if (!hint) {
        hint = document.createElement('small');
        hint.id = 'brew-method-lock-hint';
        hint.style.cssText = 'display: none; margin-top: 0.35rem; color: var(--text-muted, #888);';
        carrier.after(hint);
    }
    // The "add new method" row would pick a method the device already decides.
    const addRow = group && group.querySelector('#new-method-input');
    const addControls = addRow ? [addRow, addRow.nextElementSibling] : [];

    const locked = !!method;
    if (locked) setFieldValue(methodEl, method);
    methodEl.disabled = locked;
    carrier.disabled = !locked;
    carrier.value = locked ? method : '';
    addControls.forEach(el => { if (el) el.disabled = locked; });
    hint.textContent = locked ? `Set by ${deviceEl.value} — change the device to change it.` : '';
    hint.style.display = locked ? 'block' : 'none';
}

document.addEventListener('DOMContentLoaded', () => syncMethodToDevice());

// Fill the brew form from a prefill payload — a template's or a past brew's, which
// share field names. Fields the payload leaves null keep what the form already has.
function applyPrefill(data) {
    const fieldMap = {
        roaster: 'roaster', bean_name: 'bean_name', bean_origin: 'bean_origin',
        bean_process: 'bean_process', roast_date: 'roast_date', roast_level: 'roast_level',
        bean_amount_grams: 'bean_amount_grams', grind_setting: 'grind_setting',
        grind_suggestion_um: 'grind_suggestion_um',
        grinder: 'grinder', bloom_time_seconds: 'bloom_time_seconds',
        bloom_water_ml: 'bloom_water_ml', water_amount_ml: 'water_amount_ml',
        brew_method: 'brew_method', brew_device: 'brew_device',
        first_pour_grams: 'first_pour_grams', second_pour_grams: 'second_pour_grams',
        final_pour_grams: 'final_pour_grams', pour_method: 'pour_method',
        water_filter_type: 'water_filter_type',
        altitude_ft: 'altitude_ft', notes: 'notes',
    };
    for (const [key, formName] of Object.entries(fieldMap)) {
        const el = document.querySelector(`[name="${formName}"]`);
        if (el && data[key] != null) setFieldValue(el, data[key]);
    }
    // Point the bean picker at the prefill's coffee, so loading a recipe doesn't
    // look like a brand new bean about to be minted.
    const beanEl = document.querySelector('[name="bean_id"]');
    if (beanEl && data.bean_id != null) {
        beanEl.value = String(data.bean_id);
        if (beanEl.value) beanPicked(beanEl);
    }
    // Time fields render as m:ss
    for (const field of ['brew_time_seconds', 'bloom_pour_time_seconds',
                         'first_pour_time_seconds', 'second_pour_time_seconds',
                         'final_pour_time_seconds']) {
        if (data[field] != null) {
            const el = document.querySelector(`[name="${field}"]`);
            if (el) {
                const m = Math.floor(data[field] / 60);
                const s = data[field] % 60;
                el.value = `${m}:${String(s).padStart(2, '0')}`;
            }
        }
    }
    // Handle water temp
    if (data.water_temp_f != null) {
        const tempInput = document.getElementById('water-temp-input');
        if (tempInput) tempInput.value = data.water_temp_f;
        toggleTemp('F');
    } else if (data.water_temp_c != null) {
        const tempInput = document.getElementById('water-temp-input');
        if (tempInput) tempInput.value = data.water_temp_c;
        toggleTemp('C');
    }
    // Handle flavor notes checkboxes
    if (data.flavor_notes_expected) {
        const notes = data.flavor_notes_expected.split(', ');
        document.querySelectorAll('[name="flavor_notes_expected"]').forEach(cb => {
            cb.checked = notes.includes(cb.value);
        });
        enforceCheckboxLimit(4);
    }
    // The device was set directly, which fires no change event — apply its lock.
    syncMethodToDevice();
}

// Template loading
async function loadTemplate(selectEl) {
    const id = selectEl.value;
    // Always reset the form first
    resetBrewForm();
    applyFirstBrewHint(selectEl);
    if (!id) return;
    try {
        // The template, with anything it leaves blank carried over from its last brew
        const resp = await fetch(`/api/v1/templates/${id}/prefill`);
        if (!resp.ok) return;
        const data = await resp.json();
        applyPrefill(data);
        // Set template_id hidden field
        const tplIdEl = document.querySelector('[name="template_id"]');
        if (tplIdEl) tplIdEl.value = id;
        showTemplateProductLink(data.product_url);
        // The loaded recipe is what a dose change scales from
        captureDoseBaseline();
    } catch (e) {
        console.error('Failed to load template:', e);
    }
}

// Copy a past brew into the new-brew form (/brews/new?copy=<id>), for coffees with
// no template: everything but the date, rating, notes and flags comes over, and only
// what's different needs changing. The brew links to a template at save time if its
// coffee has one, so no template_id is set here.
async function loadBrewCopy(brewId) {
    resetBrewForm();
    try {
        const resp = await fetch(`/api/v1/brews/${brewId}/prefill`);
        if (!resp.ok) return;
        applyPrefill(await resp.json());
        // A dose change on the copy scales its pours, as it does for a template.
        captureDoseBaseline();
    } catch (e) {
        console.error('Failed to copy brew:', e);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const form = document.querySelector('form[data-copy-from]');
    if (form) loadBrewCopy(form.dataset.copyFrom);
});

// Slider value display
function updateSliderValue(slider) {
    const display = slider.parentElement.querySelector('.slider-value');
    if (display) display.textContent = slider.value;
}

// Init sliders on page load
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('input[type="range"]').forEach(slider => {
        updateSliderValue(slider);
        slider.addEventListener('input', () => updateSliderValue(slider));
    });
    // Init checkbox limit on load
    enforceCheckboxLimit(4);
});

// Temperature toggle — single input field, switch between F and C
let currentTempUnit = 'F';
function toggleTemp(unit) {
    const input = document.getElementById('water-temp-input');
    const unitInput = document.getElementById('water-temp-unit');
    const btns = document.querySelectorAll('.temp-toggle button');

    btns.forEach(b => b.classList.remove('active'));
    document.querySelector(`.temp-toggle button[data-unit="${unit}"]`).classList.add('active');

    // Convert existing value
    if (input && input.value && unit !== currentTempUnit) {
        const val = parseFloat(input.value);
        if (unit === 'C') {
            input.value = Math.round((val - 32) * 5 / 9 * 10) / 10;
            input.placeholder = 'e.g., 96';
        } else {
            input.value = Math.round(val * 9 / 5 + 32);
            input.placeholder = 'e.g., 205';
        }
    } else if (input && !input.value) {
        input.placeholder = unit === 'C' ? 'e.g., 96' : 'e.g., 205';
    }

    if (unitInput) unitInput.value = unit;
    currentTempUnit = unit;
}

// Limit flavor note checkboxes to max selections
function limitCheckboxes(checkbox, max) {
    const checked = document.querySelectorAll('[name="flavor_notes_expected"]:checked');
    if (checked.length > max) {
        checkbox.checked = false;
    }
    enforceCheckboxLimit(max);
}

function enforceCheckboxLimit(max) {
    const checked = document.querySelectorAll('[name="flavor_notes_expected"]:checked');
    const all = document.querySelectorAll('[name="flavor_notes_expected"]');
    // Always enable all checkboxes — the limitCheckboxes handler prevents exceeding max
    all.forEach(cb => cb.disabled = false);
}

// Inline add flavor note via API (no form submission)
async function addFlavorNote() {
    const input = document.getElementById('new-flavor-input');
    const name = input.value.trim();
    if (!name) return;
    try {
        const resp = await fetch('/api/v1/lookups/flavor-notes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name }),
        });
        if (!resp.ok) {
            if (resp.status === 422) {
                alert('Invalid flavor note name.');
            }
            return;
        }
        const note = await resp.json();
        // Add new checkbox pill to the container, pre-selected (adding it means you want it)
        // unless the 4-note limit is already hit
        const checkedCount = document.querySelectorAll('[name="flavor_notes_expected"]:checked').length;
        const checked = checkedCount < 4 ? ' checked' : '';
        const container = document.getElementById('flavor-checkboxes');
        const label = document.createElement('label');
        label.className = 'checkbox-pill';
        label.innerHTML = `<input type="checkbox" name="flavor_notes_expected" value="${note.name}"${checked} onchange="limitCheckboxes(this, 4)"><span>${note.name}</span>`;
        container.appendChild(label);
        input.value = '';
        enforceCheckboxLimit(4);
        // Re-apply search filter if active
        const search = document.getElementById('flavor-search');
        if (search && search.value) filterFlavorNotes(search.value);
    } catch (e) {
        console.error('Failed to add flavor note:', e);
    }
}

// Filter flavor note pills by search text
function filterFlavorNotes(query) {
    const q = query.toLowerCase();
    document.querySelectorAll('#flavor-checkboxes .checkbox-pill').forEach(pill => {
        const text = pill.querySelector('span').textContent.toLowerCase();
        pill.style.display = text.includes(q) || pill.querySelector('input').checked ? '' : 'none';
    });
}

// Inline add brew device via API
async function addBrewDevice() {
    const input = document.getElementById('new-device-input');
    const name = input.value.trim();
    if (!name) return;
    try {
        const resp = await fetch('/api/v1/lookups/brew-devices', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name }),
        });
        if (!resp.ok) return;
        const device = await resp.json();
        // Add to select dropdown
        const select = document.querySelector('select[name="brew_device"]');
        if (select) {
            const opt = document.createElement('option');
            opt.value = device.name;
            opt.textContent = device.name;
            opt.selected = true;
            select.appendChild(opt);
            // A new device has no method yet, so this unlocks the method to pick one.
            syncMethodToDevice(select);
        }
        input.value = '';
    } catch (e) {
        console.error('Failed to add brew device:', e);
    }
}

// Inline add brew method via API
async function addBrewMethod() {
    const input = document.getElementById('new-method-input');
    const name = input.value.trim();
    if (!name) return;
    try {
        const resp = await fetch('/api/v1/lookups/brew-methods', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name }),
        });
        if (!resp.ok) return;
        const method = await resp.json();
        const select = document.querySelector('select[name="brew_method"]');
        if (select) {
            const opt = document.createElement('option');
            opt.value = method.name;
            opt.textContent = method.name;
            opt.selected = true;
            select.appendChild(opt);
        }
        input.value = '';
    } catch (e) {
        console.error('Failed to add brew method:', e);
    }
}

// Inline add grinder via API
async function addGrinder() {
    const input = document.getElementById('new-grinder-input');
    const name = input.value.trim();
    if (!name) return;
    try {
        const resp = await fetch('/api/v1/lookups/grinders', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name }),
        });
        if (!resp.ok) return;
        const grinder = await resp.json();
        const select = document.querySelector('select[name="grinder"]');
        if (select) {
            const opt = document.createElement('option');
            opt.value = grinder.name;
            opt.textContent = grinder.name;
            opt.selected = true;
            select.appendChild(opt);
        }
        input.value = '';
    } catch (e) {
        console.error('Failed to add grinder:', e);
    }
}

// CSV export
async function exportCSV() {
    try {
        const resp = await fetch('/api/v1/brews/?limit=10000');
        if (!resp.ok) return;
        const brews = await resp.json();
        if (brews.length === 0) { alert('No brews to export'); return; }
        const headers = Object.keys(brews[0]);
        const csv = [headers.join(',')];
        for (const brew of brews) {
            csv.push(headers.map(h => {
                const v = brew[h];
                if (v == null) return '';
                const s = String(v);
                return s.includes(',') ? `"${s}"` : s;
            }).join(','));
        }
        const blob = new Blob([csv.join('\n')], { type: 'text/csv' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'brews.csv';
        a.click();
        URL.revokeObjectURL(url);
    } catch (e) {
        console.error('Export failed:', e);
    }
}

// --- Dose scaling -----------------------------------------------------------
// Changing the coffee dose rescales every water number by the same multiplier,
// so the brew ratio (and the shape of the pour schedule) is preserved.
// Pour times are left alone.
const DOSE_WATER_FIELDS = [
    'water_amount_ml', 'bloom_water_ml',
    'first_pour_grams', 'second_pour_grams', 'final_pour_grams',
];
let doseBaseline = null;  // { dose: number, water: { fieldName: number } }

function doseField() {
    return document.querySelector('[name="bean_amount_grams"]');
}

// Snapshot the current dose + water values as the recipe we scale from.
function captureDoseBaseline() {
    const input = doseField();
    if (!input) return;
    const dose = parseFloat(input.value);
    const water = {};
    DOSE_WATER_FIELDS.forEach(name => {
        const el = document.querySelector(`[name="${name}"]`);
        if (el && el.value !== '') water[name] = parseFloat(el.value);
    });
    doseBaseline = dose > 0 ? { dose, water } : null;
    hideDoseNotice();
}

function scaleWaterToDose() {
    const input = doseField();
    if (!input || !doseBaseline) return;
    const dose = parseFloat(input.value);
    if (!(dose > 0)) return;
    if (Math.abs(dose - doseBaseline.dose) < 1e-9) {
        hideDoseNotice();
        return;
    }
    // Always scale from the baseline, never from already-scaled values, so
    // rounding never compounds as you nudge the dose around.
    const mult = dose / doseBaseline.dose;
    Object.entries(doseBaseline.water).forEach(([name, base]) => {
        const el = document.querySelector(`[name="${name}"]`);
        if (el) el.value = Math.round(base * mult);
    });
    showDoseNotice(dose, mult);
}

function undoDoseScaling() {
    const input = doseField();
    if (!input || !doseBaseline) return;
    input.value = doseBaseline.dose;
    Object.entries(doseBaseline.water).forEach(([name, base]) => {
        const el = document.querySelector(`[name="${name}"]`);
        if (el) el.value = base;
    });
    hideDoseNotice();
}

function showDoseNotice(dose, mult) {
    const notice = document.getElementById('dose-scale-notice');
    if (!notice) return;
    const text = notice.querySelector('.dose-scale-text');
    const water = doseBaseline.water.water_amount_ml;
    const ratio = water ? ` — ratio 1:${(water / doseBaseline.dose).toFixed(1)} kept` : '';
    text.textContent = `Water scaled ×${mult.toFixed(3)} for ${dose} g coffee${ratio}.`;
    notice.style.display = 'flex';
}

function hideDoseNotice() {
    const notice = document.getElementById('dose-scale-notice');
    if (notice) notice.style.display = 'none';
}

document.addEventListener('DOMContentLoaded', () => {
    const input = doseField();
    if (!input) return;
    captureDoseBaseline();
    input.addEventListener('change', scaleWaterToDose);
    // A hand-edited water value becomes the new recipe to scale from.
    DOSE_WATER_FIELDS.forEach(name => {
        const el = document.querySelector(`[name="${name}"]`);
        if (el) el.addEventListener('change', captureDoseBaseline);
    });
});

// --- Roaster product link ---------------------------------------------------
// Templates can carry the roaster's product page (auto-filled by the Onyx
// importer, or typed on the template form) so the source recipe is one click away.
function productLinkLabel(url) {
    return url.includes('onyxcoffeelab.com') ? '☕ View on Onyx ↗' : '🔗 View product page ↗';
}

// Brew form: surface the selected template's product page under the picker.
function showTemplateProductLink(url) {
    const link = document.getElementById('template-product-link');
    if (!link) return;
    if (!url) {
        link.style.display = 'none';
        link.removeAttribute('href');
        return;
    }
    link.href = url;
    link.textContent = productLinkLabel(url);
    link.style.display = 'inline-block';
}

// Template form: keep the "Open page" link in step with what is typed.
function updateProductLinkPreview() {
    const input = document.getElementById('product-url-input');
    const link = document.getElementById('product-url-open');
    if (!input || !link) return;
    const url = input.value.trim();
    const ok = /^https?:\/\//i.test(url);
    link.href = ok ? url : '#';
    link.textContent = ok ? productLinkLabel(url) : '';
    link.style.display = ok ? 'inline-block' : 'none';
}

document.addEventListener('DOMContentLoaded', updateProductLinkPreview);

// --- Keeping Railway awake ---------------------------------------------------
// The host sleeps the app after a short idle period. A brew can take four
// minutes, so by the time the brew or its rating is submitted the service may
// be cold and the POST fails — and a native form POST navigates away to that
// error, taking the typed entry with it.
//
// Two defences: a heartbeat so it never sleeps while you are mid-entry, and a
// wake step before any write, which holds the page until the server answers.
const WAKE_PATH = '/health';
const HEARTBEAT_MS = 90000;   // comfortably inside the host's idle window
const FRESH_MS = 20000;       // a ping this recent means "definitely awake"
const WAKE_TIMEOUT_MS = 90000;
const nativeFetch = window.fetch.bind(window);

// The page was just served, so the app is provably awake right now.
let lastAwakeAt = Date.now();
let wakeInFlight = null;

function isAwake() {
    return Date.now() - lastAwakeAt < FRESH_MS;
}

async function ping() {
    try {
        const resp = await nativeFetch(WAKE_PATH, { cache: 'no-store' });
        if (resp.ok) {
            lastAwakeAt = Date.now();
            return true;
        }
    } catch (e) {
        // Offline or still booting — the caller decides whether to retry.
    }
    return false;
}

// Resolves true once the server answers, retrying with a short backoff.
// Concurrent callers share one attempt.
function wakeUp() {
    if (isAwake()) return Promise.resolve(true);
    if (wakeInFlight) return wakeInFlight;
    wakeInFlight = (async () => {
        const deadline = Date.now() + WAKE_TIMEOUT_MS;
        let delay = 1000;
        while (Date.now() < deadline) {
            if (await ping()) return true;
            await new Promise(r => setTimeout(r, delay));
            delay = Math.min(delay + 1000, 5000);
        }
        return false;
    })();
    wakeInFlight.finally(() => { wakeInFlight = null; });
    return wakeInFlight;
}

// Heartbeat, only while a form is on screen and the tab is visible, so an idle
// dashboard tab never keeps the service running.
function startHeartbeat() {
    if (!document.querySelector('form[method="post"]')) return;
    setInterval(() => { if (!document.hidden) ping(); }, HEARTBEAT_MS);
    // Coming back to the tab is the moment right before you click something.
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) ping();
    });
}

// --- Wake toast --------------------------------------------------------------
function wakeToast(message, isError) {
    let el = document.getElementById('wake-toast');
    if (!el) {
        el = document.createElement('div');
        el.id = 'wake-toast';
        el.className = 'wake-toast';
        document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.toggle('error', !!isError);
    el.hidden = false;
}

function hideWakeToast() {
    const el = document.getElementById('wake-toast');
    if (el) el.hidden = true;
}

// --- Native form POSTs -------------------------------------------------------
// Capture phase so this runs before any page-level submit handler.
document.addEventListener('submit', event => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    if ((form.method || '').toLowerCase() !== 'post') return;
    if (form.dataset.wakeChecked === '1' || isAwake()) return;

    event.preventDefault();
    const buttons = form.querySelectorAll('button[type="submit"], button:not([type])');
    buttons.forEach(b => { b.disabled = true; });
    wakeToast('Waking the server… your entry is safe.');

    wakeUp().then(ok => {
        buttons.forEach(b => { b.disabled = false; });
        if (ok) {
            hideWakeToast();
            // form.submit() does not re-fire this event, so there is no loop;
            // the flag is belt and braces for handlers that call requestSubmit().
            form.dataset.wakeChecked = '1';
            form.submit();
        } else {
            wakeToast("Couldn't reach the server. Nothing was lost — press save again.", true);
        }
    });
}, true);

// --- fetch-based writes ------------------------------------------------------
// Wake first for anything that changes data, wherever it is called from.
window.fetch = async function (input, init) {
    const method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    const sameOrigin = !/^https?:\/\//i.test(url) || url.startsWith(window.location.origin);
    if (sameOrigin && method !== 'GET' && method !== 'HEAD' && !isAwake()) {
        wakeToast('Waking the server…');
        const ok = await wakeUp();
        hideWakeToast();
        if (!ok) wakeToast("Couldn't reach the server. Nothing was lost — try again.", true);
    }
    return nativeFetch(input, init);
};

startHeartbeat();

// Bean picker: choosing an existing coffee fills (and hides) the name fields, so the
// form still posts a roaster and bean name while the id decides which coffee it is.
function beanPicked(select) {
    const opt = select.options[select.selectedIndex];
    const picked = !!select.value;
    const form = select.closest('form') || document;
    const roaster = form.querySelector("[name='roaster']");
    const bean = form.querySelector("[name='bean_name']");
    if (picked) {
        if (roaster) roaster.value = opt.dataset.roaster || '';
        if (bean) bean.value = opt.dataset.name || '';
    }
    form.querySelectorAll('.new-bean-field').forEach(el => { el.hidden = picked; });
}

document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll("select[name='bean_id']").forEach(beanPicked);
});
