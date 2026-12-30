let activeModal = null;

const DEFAULT_PANEL = 'panel-main';

const modalStack = new Set();

const nativeShowModal = HTMLDialogElement.prototype.showModal;
HTMLDialogElement.prototype.showModal = function () {
    modalStack.add(this);
    document.body.classList.add('modal-open');
    return nativeShowModal.call(this);
};

const nativeClose = HTMLDialogElement.prototype.close;
HTMLDialogElement.prototype.close = function () {
    modalStack.delete(this);
    if (modalStack.size === 0) {
        document.body.classList.remove('modal-open');
    }
    return nativeClose.call(this);
};

function enable_sfw_mode(button) {
    fetch('/set_sfw_mode', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded'
        },
        body: 'sfw_mode="true"'
    })
        .then(response => response.json())
        .then(data => {
            if (data.status === 'success') {
                button.classList.add('active');
                button.querySelector(':scope > span').innerText = t('nav.disable_sfw');
                button.onclick = () => disable_sfw_mode(button);
                button.querySelector(':scope > img').src = '/static/icons/shield_off.svg';
                document.querySelector('.project-identity-logo').src = '/static/icons/logo_sfw.svg';
            }
        });
}

function disable_sfw_mode(button) {
    fetch('/set_sfw_mode', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded'
        },
        body: 'sfw_mode="false"'
    })
        .then(response => response.json())
        .then(data => {
            if (data.status === 'success') {
                button.classList.remove('active');
                button.querySelector(':scope > span').innerText = t('nav.enable_sfw');
                button.onclick = () => enable_sfw_mode(button);
                button.querySelector(':scope > img').src = '/static/icons/shield_with_heart.svg';
                document.querySelector('.project-identity-logo').src = '/static/icons/logo.svg';
            }
        });
}

function getElementValue(element) {
    const tagName = element.tagName.toLowerCase();

    // Manejo de select múltiple
    if (tagName === 'select' && element.multiple) {
        return Array.from(element.selectedOptions).map(option => option.value);
    }

    // Manejo por tipo de input
    switch (element.type) {
        case 'checkbox':
            return element.checked;
        case 'number':
        case 'range':
            return element.valueAsNumber;
        default:
            return element.value;
    }
}

function updateProperties(container, button) {
    values = {}
    container.querySelectorAll(':scope input, :scope select').forEach((input) => {
        values[input.id] = getElementValue(input)
    })

    button.disabled = true;
    button.innerText = t('server.saving');

    fetch('/update_properties', {
        method: 'post',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: `serverName=${serverName}&properties=${JSON.stringify(values)}`
    })
        .then(response => response.json())
        .then(data => {
            if (data.status === 'error') {
                result = VanillaSwal.fire({
                    title: t('server.properties_error'),
                    text: errorText(data),
                    icon: 'error',
                    confirmText: t('modal.close')
                });
            } else {
                result = VanillaSwal.fire({
                    title: t('server.properties_updated'),
                    text: t('server.properties_updated_text'),
                    icon: 'success',
                    confirmText: t('modal.close')
                });

            }
        button.disabled = false;
        button.innerText = t('server.save');
        });
}

document.querySelectorAll('[data-property-select]').forEach((customSelect) => {
    const trigger = customSelect.querySelector('.property-select-trigger');
    const list = customSelect.querySelector('.property-select-list');
    const valueNode = customSelect.querySelector('.property-select-value');
    const hiddenInput = customSelect.querySelector('input[type="hidden"]');

    const close = () => {
        customSelect.classList.remove('is-open');
        list.hidden = true;
        trigger.setAttribute('aria-expanded', 'false');
    };

    trigger.addEventListener('click', () => {
        const isOpen = customSelect.classList.toggle('is-open');
        list.hidden = !isOpen;
        trigger.setAttribute('aria-expanded', String(isOpen));
    });

    list.addEventListener('click', (event) => {
        const option = event.target.closest('.property-select-option');
        if (!option) return;

        list.querySelectorAll('.property-select-option').forEach((item) => {
            const selected = item === option;
            item.classList.toggle('is-selected', selected);
            item.setAttribute('aria-selected', String(selected));
        });
        hiddenInput.value = option.dataset.value;
        valueNode.textContent = option.textContent;
        close();
    });

    document.addEventListener('click', (event) => {
        if (!customSelect.contains(event.target)) close();
    });
});

const datasets = document.getElementById('panel-control')
const serverName = datasets.dataset.server
const serverVersion = datasets.dataset.version
const serverSoftware = datasets.dataset.software

const delay = (ms) => new Promise(resolve => setTimeout(resolve, ms));

function cleanRoute() {
    return `${window.location.pathname}${window.location.search}`;
}

function showPanel(panelId) {
    document.querySelectorAll('.section').forEach((div) => {
        div.style.display = 'none';
    });

    const currentView = document.getElementById(panelId);
    if (currentView) {
        currentView.style.display = 'block';
    }
}

function changeViewFromHashOrState() {
    const panelFromHash = window.location.hash.substring(1);
    const panelFromState = window.history.state?.panel;
    const panel = panelFromHash || panelFromState || DEFAULT_PANEL;

    showPanel(panel);

    // Mantiene URL limpia pero conserva el panel actual en history.state.
    window.history.replaceState({ panel }, '', cleanRoute());
}

window.addEventListener('DOMContentLoaded', () => {
    changeViewFromHashOrState();

    document.querySelectorAll('a.nav-link[href^="#"]').forEach((link) => {
        link.addEventListener('click', (event) => {
            event.preventDefault();
            const panel = link.getAttribute('href')?.slice(1) || DEFAULT_PANEL;
            showPanel(panel);
            window.history.pushState({ panel }, '', cleanRoute());
        });
    });
});

window.addEventListener('popstate', (event) => {
    const panel = event.state?.panel || DEFAULT_PANEL;
    showPanel(panel);
});

const socket = io();

socket.on('connect', () => {
    socket.emit('join_server_room', { serverName: serverName });
    document.getElementById('connection-dot').classList.add('dot-connected')
});

socket.on('server_status', (data) => {
    const button = document.getElementById('btnStart');
    const consoleBox = document.getElementById('console');
    const status = data.status;
    const statusElement = document.getElementById('status');

    button.classList.remove('server-status-pending');
    button.removeAttribute('aria-busy');
    console.log(status);
    if (status === 1) {
        statusElement.textContent = t('server.connected');
        statusElement.style.color = '#3ba55d';
        button.innerText = t('server.turn_off');
        button.disabled = false;
        button.onclick = () => {
            result = VanillaSwal.fire({
                title: t('server.turn_off'),
                text: t('server.turn_off_confirmation'),
                showCancelButton: true,
                confirmText: t('server.turn_off_yes'),
                confirmButtonClass: 'btn btn-danger'
            }).then((result) => {
                if (result.isConfirmed) {
                    socket.emit('stop_server', { 'serverName': serverName });
                }
            });
        }
        if (!consoleBox.innerText.trim() || consoleBox.innerText.includes(t('server.waiting_startup').trim())) {
            consoleBox.innerText = t('server.waiting_console_output');
        }
    } else if (status === 0) {
        button.innerText = t('server.start');
        button.onclick = iniciar;
        button.disabled = false;
        statusElement.textContent = t('server.disconnected');
        statusElement.style.color = '#ef4444';
    } else {
        button.disabled = true;
        button.innerText = t('server.starting_button');
        statusElement.textContent = t('server.starting');
        statusElement.style.color = '#f59e0b';
    }
});

socket.on('disconnect', () => {
    document.getElementById('connection-dot').classList.remove('dot-connected')
});

function iniciar() {
    const consoleBox = document.getElementById('console');
    consoleBox.innerText = t('server.starting_console');
    const status = document.getElementById('status');
    socket.emit('start_server', { serverName: serverName }, (response => {
        if (response.status === 'ok') {
            btn = document.getElementById('btnStart');
            btn.innerText = t('server.starting_button');
            btn.disabled = true;
            status.textContent = t('server.starting');
            status.style.color = '#f59e0b';

        } else if (response.status === 'installation_needed') {
            result = VanillaSwal.fire({
                title: t('server.java_needed', { version: serverVersion, java: response.java_version }),
                showCancelButton: true,
                confirmText: t('server.java_install_yes'),
                confirmButtonClass: 'btn btn-success'
            }).then((result) => {
                if (result.isConfirmed) {
                    confirmInstalation(response.java_version);
                }
            })
        } 
        else {
            VanillaSwal.fire({
                title: t('server.start_error'),
                text: errorText(response),
                showCancelButton: false,
                confirmText: t('modal.close'),
                confirmButtonClass: 'btn btn-secondary'
            })
        }
    }));
}

function confirmInstalation(javaVersion) {
    result = VanillaSwal.fire({
        title: t('server.java_admin'),
        showCancelButton: false,
        confirmButtonClass: 'btn btn-secondary'
    })
    const consoleBox = document.getElementById('console');
    consoleBox.innerText += t('server.java_installing');
    socket.emit('install_java', { serverName: serverName, javaVersion: javaVersion }, (response) => {
        if (response.status === 'ok') {
            consoleBox.innerText += t('server.java_installed');
        } else {
            alert(t('server.java_error', { message: errorText(response) }));
        }
    });
}

function enviarComando() {
    const input = document.getElementById('cmdInput');
    if (input.value.trim() !== '') {
        const comando = input.value;
        socket.emit('send_command', { command: comando, serverName: serverName });
        const consoleBox = document.getElementById('console');
        consoleBox.innerText += `> ${comando}\n`;
        input.value = '';
    }
}

socket.on('server_ready', async (data) => {
    const status = document.getElementById('status');
    await delay(500);
    status.textContent = t('server.connected');
    status.style.color = '#3ba55d';
<<<<<<< Updated upstream
    const consoleBox = document.getElementById('console')
    consoleBox.innerText += `\n[Dashboard] Servidor listo! (${data.time}s)`;
    consoleBox.scrollTop = consoleBox.scrollHeight;
=======
<<<<<<< HEAD
<<<<<<< Updated upstream
    console = document.getElementById('console')
    console.innerText += `\n[Dashboard] Servidor listo! (${data.time}s)`;
    console.scrollTop = consoleBox.scrollHeight;
=======
    const consoleBox = document.getElementById('console')
    consoleBox.innerText += t('server.ready', { time: data.time });
    consoleBox.scrollTop = consoleBox.scrollHeight;
>>>>>>> Stashed changes
=======
    const consoleBox = document.getElementById('console')
    consoleBox.innerText += `\n[Dashboard] Servidor listo! (${data.time}s)`;
    consoleBox.scrollTop = consoleBox.scrollHeight;
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
>>>>>>> Stashed changes
    const btn = document.getElementById('btnStart');
    btn.innerText = t('server.turn_off');
    btn.disabled = false;
})

socket.on('console_output', (msg) => {
    const consoleBox = document.getElementById('console');
    // dashboard messages carry a translation key; server output carries the raw line
    consoleBox.innerText += ((msg.key ? t(msg.key, msg.params) : msg.line) + '\n');
    consoleBox.scrollTop = consoleBox.scrollHeight;
})
socket.on('system_metrics', (data) => {
    document.getElementById('metrics').innerText = `RAM: ${data.ram} MB | CPU: ${data.cpu}%`;
});

socket.on('server_stopped', () => {
    document.getElementById('btnStart').innerText = t('server.start');
    const consoleBox = document.getElementById('console');
    consoleBox.innerText += t('server.server_stopped');
    const statusElement = document.getElementById('status');
    statusElement.textContent = t('server.disconnected');
    statusElement.style.color = '#ef4444';
});

async function ipConfigure() {
    result = VanillaSwal.fire({  
        title: t('server.expose_title'),
        text: t('server.expose_text'),
        confirmText: t('server.more_info'),
        showCancelButton: true,
        cancelText: t('modal.close')
    }).then((result) => {
        if (result.isConfirmed) {
            window.open('https://pijadmin.xenomorphyk.one/expose', '_blank');
        }
    });
}

function formatOptions(arr) { 
    for (let i = 0; i < arr.length; i++) {
        arr[i] = { value: arr[i], label: arr[i] };
    }
    return arr;
}

function formatSoftwareOptions(arr) {
    for (let i = 0; i < arr.length; i++) {
        arr[i] = {
            value: arr[i],
            label: arr[i].charAt(0).toUpperCase() + arr[i].slice(1),
            disabled: arr[i] === serverSoftware
        };
    }
    return arr;
}

document.getElementById("change-version-button").addEventListener("click", async () => {await changeVersion()});
document.getElementById("change-software-button").addEventListener("click", async () => {await changeSoftware()});

async function changeVersion() {
    const paperVersions = await getPaperVersions();
    const result = await VanillaSwal.fire({
    type: 'select',
    title: t('server.change_version_title'),
    text: t('server.change_version_text'),
    selectLabel: t('server.version'),
    selectOptions: formatOptions(paperVersions),
    selectRequired: true,
    confirmText: t('server.change')
    });
    
    if (result.isConfirmed) {
        const newVersion = result.value;
        console.log({ serverName, newVersion });
        const res = await fetch('/api/servers/change_version', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ serverName, newVersion })
        });
        const data = await res.json();
        if (data.status === 'ok') {
            VanillaSwal.fire({
                title: t('server.version_changed'),
                text: t('server.version_changed_text', { version: newVersion }),
                icon: 'success',
                confirmText: t('modal.close'),
                showCancelButton: false
            });
            document.getElementById('version').textContent = newVersion;
        } else {
            VanillaSwal.fire({
                title: t('server.change_version_error'),
                text: errorText(data),
                icon: 'error',
                confirmText: t('modal.close'),
                showCancelButton: false
            });
        }
    }
}

async function changeSoftware() {
    const softwareOptions = ['vanilla', 'paper'];
    const result = await VanillaSwal.fire({
        type: 'select',
        title: t('server.change_software_title'),
        text: t('server.change_software_text'),
        selectLabel: t('server.software'),
        selectOptions: formatSoftwareOptions(softwareOptions),
        selectRequired: true,
        confirmText: t('server.change')
    });
    if (result.isConfirmed) {
        const newSoftware = result.value;
        console.log({ serverName, newSoftware });
        const res = await fetch('/api/servers/change_software', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ serverName, newSoftware })
        });
        const data = await res.json();
        if (data.status === 'ok') {
            VanillaSwal.fire({
                title: t('server.software_changed'),
                text: t('server.software_changed_text', { software: newSoftware }),
                icon: 'success',
                confirmText: t('modal.close'),
                showCancelButton: false
            });
            document.getElementById('software').textContent = newSoftware.charAt(0).toUpperCase() + newSoftware.slice(1);
        } else {
            VanillaSwal.fire({
                title: t('server.change_software_error'),
                text: errorText(data),
                icon: 'error',
                confirmText: t('modal.close'),
                showCancelButton: false
            });
        }
    }
}