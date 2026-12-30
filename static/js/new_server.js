const form = document.getElementById('create-server-form');

// Custom Select Handler Class
class CustomSelectHandler {
  constructor(selector) {
    this.customSelect = document.querySelector(selector);
    if (!this.customSelect) return;
    
    this.trigger = this.customSelect.querySelector('.custom-select-trigger');
    this.listbox = this.customSelect.querySelector('.custom-select-list');
    this.valueNode = this.customSelect.querySelector('.custom-select-value');
    this.hiddenInput = this.customSelect.closest('label')?.querySelector('input[type="hidden"]') || 
                       this.customSelect.closest('.form-field')?.querySelector('input[type="hidden"]');
    this.options = Array.from(this.listbox.querySelectorAll('.custom-select-option:not(.is-category)'));
    
    this.isOpen = false;
    this.activeIndex = -1;
    this.selectedIndex = -1;
    
    this.init();
  }
  
  init() {
    this.trigger.addEventListener('click', () => this.toggle());
    this.trigger.addEventListener('keydown', (e) => this.handleKeyDown(e));
    this.listbox.addEventListener('click', (e) => this.handleClick(e));
    this.listbox.addEventListener('mousemove', (e) => this.handleMouseMove(e));
    document.addEventListener('mousedown', (e) => this.handleClickOutside(e));
  }
  
  isOptionDisabled(option) {
    return option.classList.contains('is-disabled') || option.getAttribute('aria-disabled') === 'true';
  }
  
  firstEnabledIndex() {
    return this.options.findIndex((opt) => !this.isOptionDisabled(opt));
  }
  
  setActiveIndex(index) {
    this.options.forEach((option, i) => {
      option.classList.toggle('is-active', i === index);
    });
    
    this.activeIndex = index;
    if (this.activeIndex >= 0) {
      this.trigger.setAttribute('aria-activedescendant', this.options[this.activeIndex].id);
      this.options[this.activeIndex].scrollIntoView({ block: 'nearest' });
    } else {
      this.trigger.removeAttribute('aria-activedescendant');
    }
  }
  
  moveActive(direction) {
    if (!this.options.length) return;
    
    let index = this.activeIndex;
    if (index < 0) {
      index = this.selectedIndex >= 0 ? this.selectedIndex : this.firstEnabledIndex();
    }
    
    for (let i = 0; i < this.options.length; i++) {
      index = (index + direction + this.options.length) % this.options.length;
      if (!this.isOptionDisabled(this.options[index])) {
        this.setActiveIndex(index);
        return;
      }
    }
  }
  
  toggle() {
    if (this.isOpen) {
      this.close();
    } else {
      this.open();
    }
  }
  
  open() {
    if (this.isOpen) return;
    
    this.isOpen = true;
    this.customSelect.classList.add('is-open');
    this.listbox.hidden = false;
    this.trigger.setAttribute('aria-expanded', 'true');
    
    const fallback = this.selectedIndex >= 0 ? this.selectedIndex : this.firstEnabledIndex();
    this.setActiveIndex(fallback);
  }
  
  close({ restoreFocus = false } = {}) {
    if (!this.isOpen) return;
    
    this.isOpen = false;
    this.customSelect.classList.remove('is-open');
    this.listbox.hidden = true;
    this.trigger.setAttribute('aria-expanded', 'false');
    if (restoreFocus) {
      this.trigger.focus();
    }
  }
  
  selectIndex(index) {
    if (index < 0 || index >= this.options.length || this.isOptionDisabled(this.options[index])) {
      return;
    }
    
    this.selectedIndex = index;
    const option = this.options[index];
    const value = option.dataset.value || '';
    
    this.options.forEach((item, i) => {
      const selected = i === index;
      item.classList.toggle('is-selected', selected);
      item.setAttribute('aria-selected', selected ? 'true' : 'false');
    });
    
    if (this.hiddenInput) {
      this.hiddenInput.value = value;
      this.hiddenInput.setCustomValidity('');
    }
    // copy the nodes, not just the text, to keep the pills
    this.valueNode.replaceChildren(...option.cloneNode(true).childNodes);
    this.valueNode.classList.remove('is-placeholder');
  }
  
  handleKeyDown(event) {
    switch (event.key) {
      case 'ArrowDown':
        event.preventDefault();
        if (!this.isOpen) this.open();
        this.moveActive(1);
        break;
      case 'ArrowUp':
        event.preventDefault();
        if (!this.isOpen) this.open();
        this.moveActive(-1);
        break;
      case 'Enter':
      case ' ':
        event.preventDefault();
        if (!this.isOpen) {
          this.open();
        } else if (this.activeIndex >= 0) {
          this.selectIndex(this.activeIndex);
          this.close({ restoreFocus: true });
        }
        break;
      case 'Escape':
        if (this.isOpen) {
          event.preventDefault();
          this.close({ restoreFocus: true });
        }
        break;
      case 'Tab':
        this.close();
        break;
    }
  }
  
  handleClick(event) {
    // the list sits inside a <label>, which would forward this click to the trigger and reopen it
    event.preventDefault();
    const option = event.target.closest('.custom-select-option');
    if (!option || this.isOptionDisabled(option)) {
      return;
    }
    
    const index = this.options.indexOf(option);
    this.selectIndex(index);
    this.setActiveIndex(index);
    this.close({ restoreFocus: true });
  }
  
  handleMouseMove(event) {
    const option = event.target.closest('.custom-select-option');
    if (!option || this.isOptionDisabled(option)) {
      return;
    }
    
    const index = this.options.indexOf(option);
    if (index !== this.activeIndex) {
      this.setActiveIndex(index);
    }
  }
  
  handleClickOutside(event) {
    if (!this.customSelect.contains(event.target)) {
      this.close();
    }
  }
  
  updateOptions(optionsList) {
    this.listbox.innerHTML = '';
    this.options = [];
    this.selectedIndex = -1;
    this.activeIndex = -1;
    
    optionsList.forEach((opt, index) => {
      if (opt.isCategory) {
        const category = document.createElement('li');
        category.className = 'custom-select-category';
        category.textContent = opt.label;
        this.listbox.appendChild(category);
      } else {
        const li = document.createElement('li');
        li.id = opt.id || `version-option-${index}`;
        li.className = 'custom-select-option';
        li.setAttribute('role', 'option');
        li.setAttribute('data-value', opt.value);
        li.textContent = opt.label;
        if (opt.channel) {
          const pill = document.createElement('span');
          pill.className = 'tag-pill tag-pill-orange';
          pill.textContent = opt.channel.toUpperCase();
          li.append(' ', pill);
        }
        this.listbox.appendChild(li);
        this.options.push(li);
      }
    });
    
    // keep the chosen version only if the new list has it, so its pill is never stale
    const current = this.hiddenInput?.value;
    const index = current ? this.options.findIndex((li) => li.dataset.value === current) : -1;
    if (index >= 0) {
      this.selectIndex(index);
    } else {
      if (this.hiddenInput) this.hiddenInput.value = '';
      this.valueNode.textContent = t('new_server.select_one');
      this.valueNode.classList.add('is-placeholder');
    }
  }
}

// Initialize selects
const softwareSelect = new CustomSelectHandler('[data-custom-select]');
const versionSelect = new CustomSelectHandler('[data-custom-select-version]');

// Hidden inputs
const hiddenSoftware = document.getElementById('software');

// Stage management
const currentStageInput = document.getElementById('current-stage');
const btnNextStage = document.getElementById('btn-next-stage');
const btnPrevStage = document.getElementById('btn-prev-stage');
const stage1 = document.getElementById('stage-1');
const stage2 = document.getElementById('stage-2');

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

<<<<<<< Updated upstream
=======
<<<<<<< HEAD
<<<<<<< Updated upstream
=======
=======
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
>>>>>>> Stashed changes
// Stage management
const goToStage = async (stageNumber) => {
  currentStageInput.value = stageNumber;
  
  document.querySelectorAll('.form-stage').forEach(stage => {
    stage.hidden = true;
  });
  
  const targetStage = document.getElementById(`stage-${stageNumber}`);
  if (targetStage) {
    targetStage.hidden = false;
  }
  
  if (stageNumber === 2) {
    await loadVersionsForSoftware();
  }
};

const loadVersionsForSoftware = async () => {
  const software = hiddenSoftware.value;
  if (!software) return;
  
  const versionTrigger = document.getElementById('version-trigger');
  versionTrigger.disabled = true;
  
  try {
    const res = await fetch(`/api/servers/versions/${software}`);
    if (!res.ok) {
      throw new Error('Failed to load versions');
    }
    const data = await res.json();
    
    // Build grouped options with categories
    const optionsList = [];
    if (data.versions && data.versions.length > 0) {
      // Group versions by major version (e.g., 1.20.x, 1.21.x)
      const grouped = {};
      data.versions.forEach(version => {
        const major = version.split('.').slice(0, 2).join('.');
        if (!grouped[major]) grouped[major] = [];
        grouped[major].push(version);
      });
      
      // Add grouped versions to options
      // numeric: true so that 1.21 sorts above 1.9
      Object.keys(grouped).sort((a, b) => b.localeCompare(a, undefined, { numeric: true })).forEach(major => {
        optionsList.push({ isCategory: true, label: `${major}.x` });
        grouped[major].forEach(version => {
          optionsList.push({
            id: `version-${version}`,
            label: version,
            value: version,
            channel: data.channels?.[version]
          });
        });
      });
    } else {
      optionsList.push({
        id: 'version-empty',
<<<<<<< Updated upstream
        label: 'No versions available',
=======
<<<<<<< HEAD
        label: t('new_server.no_versions'),
=======
        label: 'No versions available',
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
>>>>>>> Stashed changes
        value: ''
      });
    }
    
    versionSelect.updateOptions(optionsList);
  } catch (err) {
    console.error('Error loading versions:', err);
    versionSelect.updateOptions([{
      id: 'version-error',
<<<<<<< Updated upstream
      label: 'Error loading versions',
=======
<<<<<<< HEAD
      label: t('new_server.versions_error'),
=======
      label: 'Error loading versions',
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
>>>>>>> Stashed changes
      value: ''
    }]);
  } finally {
    versionTrigger.disabled = false;
  }
};

btnNextStage.addEventListener('click', async (e) => {
<<<<<<< Updated upstream
=======
<<<<<<< HEAD
>>>>>>> Stashed changes
  e.preventDefault();
  
  const name = form.name.value.trim();
  if (!name) {
    form.name.reportValidity();
    return;
  }
  
  if (!hiddenSoftware.value) {
    hiddenSoftware.setCustomValidity(t('new_server.select_a_software'));
    hiddenSoftware.reportValidity();
    softwareSelect.open();
    return;
  }
  
  const software = hiddenSoftware.value;
  if (software === 'spigot') {
    VanillaSwal.fire({
      title: t('new_server.cannot_create_server'),
      text: t('new_server.spigot'),
    });
    return;
  }
  
  await goToStage(2);
});

btnPrevStage.addEventListener('click', (e) => {
  e.preventDefault();
  goToStage(1);
});

<<<<<<< Updated upstream
=======
>>>>>>> Stashed changes
form.addEventListener('submit', async (e) => {
=======
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
  e.preventDefault();
  
  const name = form.name.value.trim();
  if (!name) {
    form.name.reportValidity();
    return;
  }
  
  if (!hiddenSoftware.value) {
    hiddenSoftware.setCustomValidity(t('new_server.select_a_software'));
    hiddenSoftware.reportValidity();
    softwareSelect.open();
    return;
  }
  
  const software = hiddenSoftware.value;
  if (software === 'spigot') {
    VanillaSwal.fire({
      title: t('new_server.cannot_create_server'),
      text: t('new_server.spigot'),
    });
    return;
  }
  
  await goToStage(2);
});

btnPrevStage.addEventListener('click', (e) => {
  e.preventDefault();
  goToStage(1);
});

>>>>>>> Stashed changes
form.addEventListener('submit', async (e) => {
  e.preventDefault();

  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  button.textContent = t('new_server.creating_server');

  const data = {
    name: form.name.value.trim(),
    version: document.getElementById('version').value.trim(),
    software: hiddenSoftware.value
  };

  try {
    const res = await fetch('/api/servers/new', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });

    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      VanillaSwal.fire({
<<<<<<< Updated upstream
        title: t('new_server.cannot_create_server'),
        text: body.message || t('new_server.unexpected_error'),
=======
<<<<<<< HEAD
<<<<<<< Updated upstream
        title: t('new_server.cannot_create_server'), // No se pudo crear el servidor
        text: body.message || t('new_server.unexpected_error'), // Ha ocurrido un error inesperado.
=======
        title: t('new_server.cannot_create_server'),
        text: errorText(body),
>>>>>>> Stashed changes
=======
        title: t('new_server.cannot_create_server'),
        text: body.message || t('new_server.unexpected_error'),
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
>>>>>>> Stashed changes
      })
      return;
    }

    window.location.href = `/${window.APP_LANG}/server/${data.name}`;
  } catch (err) {
    VanillaSwal.fire({
      title: t('new_server.cannot_create_server'),
      text: t('new_server.check_internet_connection'),
    })
  } finally {
    button.disabled = false;
    button.textContent = t('new_server.create_server');
  }
});
