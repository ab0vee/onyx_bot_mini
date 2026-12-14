const root = document.getElementById('onyx-app');
const tg = window.Telegram?.WebApp;
const notice = root.querySelector('#ox-notice');
const icon = (name) => '<svg aria-hidden="true"><use href="/assets/icons.svg#' + name + '"></use></svg>';
const user = tg?.initDataUnsafe?.user;
const draft = { car: '', name: [user?.first_name, user?.last_name].filter(Boolean).join(' '), phone: '' };
let orders = [];
let pendingSubmission;
let busy = false;
let noticeTimer;

function showNotice(message) {
  clearTimeout(noticeTimer);
  notice.textContent = message;
  notice.hidden = false;
  noticeTimer = setTimeout(() => {
    notice.hidden = true;
  }, 5000);
}

async function request(path, data) {
  if (!tg?.initData) throw new Error('Откройте приложение через бота в Telegram.');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 25000);
  try {
    const response = await fetch('/api/orders' + path, {
      method: data ? 'POST' : 'GET',
      headers: { 'X-Telegram-Init-Data': tg.initData, 'Content-Type': 'application/json' },
      body: data ? JSON.stringify(data) : undefined,
      signal: controller.signal,
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Не удалось обработать заявку.');
    return result;
  } catch (error) {
    if (error instanceof TypeError || error instanceof SyntaxError || error.name === 'AbortError') {
      throw new Error('Нет ответа от сервера. Проверьте «Мои заявки» и попробуйте ещё раз.');
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

async function perform(action, message) {
  if (busy) return;
  busy = true;
  root.setAttribute('aria-busy', 'true');
  root.inert = true;
  const button = foot.querySelector('button');
  const original = button.innerHTML;
  button.textContent = message;
  notice.hidden = true;
  try {
    await action();
  } catch (error) {
    showNotice(error.message);
  } finally {
    button.innerHTML = original;
    root.inert = false;
    root.removeAttribute('aria-busy');
    busy = false;
  }
}

function showOrders() {
  return perform(async () => {
    orders = await request('');
    if (page === 'success') history = [];
    else if (page !== 'orders') history.push({ page, selected, scroll: body.scrollTop });
    page = 'orders';
    render();
  }, 'Загружаем заявки…');
}

async function compressPhoto(url) {
  if (!url) return '';
  const image = new Image();
  image.src = url;
  try {
    await image.decode();
  } catch {
    throw new Error('Не удалось открыть фото. Выберите другое изображение.');
  }
  const scale = Math.min(1, 1500 / Math.max(image.naturalWidth, image.naturalHeight));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(image.naturalWidth * scale);
  canvas.height = Math.round(image.naturalHeight * scale);
  canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', 0.83).split(',')[1];
}
const body = root.querySelector('#ox-body');
const foot = root.querySelector('#ox-foot');
const back = root.querySelector('#ox-back');
const more = root.querySelector('#ox-more');
const shade = root.querySelector('#ox-shade');
const sheet = root.querySelector('#ox-sheet');
const bar = root.querySelector('.ox-bar');
const services = [
  ['Полировка', 'Полировка кузова', 'Подготовка кузова', 'Полировка лака', 'Проверка под светом'],
  [
    'Тонировка',
    'Тонировка стёкол',
    'Подбор плёнки и степени затемнения',
    'Очистка и подготовка стёкол',
    'Нанесение плёнки и проверка краёв',
  ],
  [
    'Химчистка',
    'Химчистка салона',
    'Осмотр материалов и подбор состава',
    'Чистка сидений, пластика и ковров',
    'Сушка и проверка салона',
  ],
  [
    'Покраска',
    'Покраска кузова',
    'Осмотр повреждения и подбор цвета',
    'Подготовка поверхности',
    'Нанесение краски и лака',
  ],
  [
    'Мелкий ремонт',
    'Мелкий ремонт',
    'Осмотр повреждения',
    'Согласование способа ремонта',
    'Устранение дефекта и осмотр детали',
  ],
  [
    'Двойные стёкла',
    'Установка двойных стёкол',
    'Проверка совместимости',
    'Установка стёкол и механизмов',
    'Проверка работы стеклоподъёмников',
  ],
  [
    'Шумоизоляция',
    'Шумоизоляция',
    'Выбор зон обработки',
    'Подготовка и укладка материалов',
    'Сборка и проверка салона',
  ],
  [
    'Твёрдый воск',
    'Нанесение твёрдого воска',
    'Мойка и очистка кузова',
    'Нанесение воска',
    'Полировка поверхности микрофиброй',
  ],
  [
    'Антидождь',
    'Антидождь для стёкол',
    'Очистка поверхности стёкол',
    'Нанесение водоотталкивающего состава',
    'Проверка покрытия водой',
  ],
];
let attachedPhoto = '';
let page = 'home';
let selected = 0;
let split = 48;
let history = [];
let sheetTrigger;
const escapeText = (text) => {
  const node = document.createElement('span');
  node.textContent = text;
  return node.innerHTML;
};
function photo(index, extra = '') {
  const x = (index % 3) * 50;
  const y = (Math.floor(index / 3) * 100) / 3;
  return '<span class="ox-photo ' + extra + '" style="--ox-x:' + x + '%;--ox-y:' + y + '%"></span>';
}
function thumb(index, mini = false) {
  return '<span class="ox-thumb' + (mini ? ' ox-mini' : '') + '">' + photo(index + 3) + '</span>';
}
function row(action, symbol, label, subtitle = '') {
  return (
    '<button class="ox-row" data-go="' +
    action +
    '">' +
    icon(symbol) +
    '<span>' +
    label +
    (subtitle ? '<small>' + subtitle + '</small>' : '') +
    '</span>' +
    icon('chevron-right') +
    '</button>'
  );
}
function catalog(all) {
  return (
    '<div class="ox-grid">' +
    services
      .slice(0, all ? 9 : 4)
      .map(
        ([label], i) =>
          '<button class="ox-tile' +
          (label.length > 12 ? ' ox-long' : '') +
          '" data-service="' +
          i +
          '">' +
          photo(i + 3) +
          '<strong>' +
          label +
          '</strong><small>Цена договорная</small></button>',
      )
      .join('') +
    '</div>'
  );
}
function home() {
  return (
    '<div class="ox-hero">' +
    photo(0) +
    '<div class="ox-brandline">' +
    '<div class="ox-word" aria-label="Onyx Detail">ONYX<b></b><small>DETAIL</small></div>' +
    '<button class="ox-town" data-go="contacts">' +
    icon('map-pin') +
    'Орск</button></div></div>' +
    '<div class="ox-home"><div class="ox-section"><h1>Услуги</h1><button class="ox-all" data-go="catalog">Все услуги' +
    icon('arrow-up-right') +
    '</button></div>' +
    catalog(false) +
    '<div class="ox-list">' +
    row('orders', 'clipboard-list', 'Мои заявки') +
    row('contacts', 'map-pin', 'Контакты', 'Орск, проспект Мира, 11') +
    '</div></div>'
  );
}
function comparison() {
  return (
    '<div class="ox-feature ox-comparison" style="--split:' +
    split +
    '%">' +
    photo(2) +
    photo(1, 'ox-before') +
    '<span class="ox-tag" style="left:12px">До</span><span class="ox-tag" style="right:12px">После</span>' +
    '<div class="ox-handle"><span>' +
    icon('chevron-left') +
    icon('chevron-right') +
    '</span></div>' +
    '<input class="ox-range" type="range" min="0" max="100" value="' +
    split +
    '" aria-label="Сравнить кузов до и после полировки"></div>'
  );
}
function details() {
  const item = services[selected];
  return (
    '<div class="ox-padded"><h1>' +
    item[1] +
    '</h1><p class="ox-sub">Цена договорная</p>' +
    (selected === 0 ? comparison() : '<div class="ox-feature">' + photo(selected + 3) + '</div>') +
    '<h2>Что входит</h2><ul class="ox-steps">' +
    item
      .slice(2)
      .map((step) => '<li>' + icon('check') + step + '</li>')
      .join('') +
    '</ul></div>'
  );
}
function attachment() {
  if (attachedPhoto)
    return (
      '<button class="ox-attach" type="button" data-go="remove-photo"><img src="' +
      attachedPhoto +
      '" alt="Выбранное фото"> Удалить фото' +
      icon('x') +
      '</button>'
    );
  return (
    '<label class="ox-attach">' +
    icon('camera') +
    'Добавить фото автомобиля<input id="ox-file" aria-label="Фото автомобиля" type="file" accept="image/*"></label>'
  );
}
function requestForm() {
  return (
    '<div class="ox-padded"><h1>Заявка</h1>' +
    '<button type="button" class="ox-summary" data-go="pick" aria-label="Изменить услугу">' +
    thumb(selected) +
    '<span><strong>' +
    services[selected][1] +
    '</strong><span class="ox-muted">Цена договорная</span></span>' +
    icon('pencil') +
    '</button>' +
    '<form id="ox-form" autocomplete="off" novalidate>' +
    '<label class="ox-field">Марка и модель<input name="car" maxlength="100" placeholder="Например, BMW M4"></label>' +
    '<label class="ox-field">Имя и фамилия<input name="name" maxlength="120" placeholder="Иван Петров"></label>' +
    '<label class="ox-field">Телефон<input name="phone" type="tel" inputmode="tel" maxlength="24" placeholder="+7 900 000-00-00"></label>' +
    '<div id="ox-attachment">' +
    attachment() +
    '</div><div role="alert" class="ox-alert" hidden></div></form>' +
    '<p class="ox-muted ox-note">Администратор перезвонит, чтобы согласовать цену и время визита.</p></div>'
  );
}
function receipt(order) {
  const status = order.cancelled
    ? '<b class="ox-cancelled">Отменена</b>'
    : '<b>' + escapeText(order.status) + '</b>';
  const cancel =
    order.cancelled || order.completed
      ? ''
      : '<button class="ox-cancel-link" data-go="cancel" data-order="' +
        order.id +
        '">Отменить заявку</button>';
  return (
    '<div class="ox-receipt"><div class="ox-reference">Заявка №' +
    order.id +
    status +
    '</div>' +
    '<strong>' +
    escapeText(order.service) +
    '</strong><p>' +
    escapeText(order.car) +
    '</p><p class="ox-muted">' +
    escapeText(order.name) +
    '</p><p class="ox-muted">' +
    escapeText(order.phone) +
    '</p>' +
    (order.image ? '<span class="ox-muted">Фото прикреплено</span>' : '') +
    cancel +
    '</div>'
  );
}
function success() {
  const heading = orders[0].cancelled
    ? '<div class="ox-stamp ox-removed">' + icon('x') + '</div><h1>Заявка отменена</h1>'
    : '<div class="ox-stamp">' + icon('check') + '</div><h1>Заявка оформлена</h1>';
  return (
    '<div class="ox-center">' +
    heading +
    (orders[0].cancelled
      ? ''
      : '<p class="ox-muted ox-note">Администратор свяжется с вами по телефону.</p>') +
    receipt(orders[0]) +
    '<button class="ox-textbtn" data-go="orders">Мои заявки' +
    icon('arrow-up-right') +
    '</button></div>'
  );
}
function myOrders() {
  return (
    '<div class="ox-padded"><h1>Мои заявки</h1>' +
    (orders.length
      ? orders.map(receipt).join('')
      : '<div class="ox-center"><h2>Заявок пока нет</h2><p class="ox-muted ox-note">Выберите услугу и заполните форму. Здесь появится ваша заявка.</p></div>') +
    '</div>'
  );
}
function contacts() {
  return (
    '<div class="ox-padded"><h1>Контакты</h1><p class="ox-sub">Onyx Detail · Орск</p><div class="ox-feature" style="aspect-ratio:1.55">' +
    photo(0) +
    '</div>' +
    [
      [
        'map-pin',
        'Адрес',
        'Орск, проспект Мира, 11',
        'https://yandex.ru/maps/?pt=58.5038702,51.2284045&z=18',
      ],
      ['phone', 'Телефон', '+7 905 846-60-14', 'tel:+79058466014'],
      ['send', 'Telegram', '@logicx_0', 'https://t.me/logicx_0'],
      [
        'images',
        'Instagram',
        '@onyx.detail.orsk',
        'https://www.instagram.com/onyx.detail.orsk?avpt=MTBmbHFuaXhoMGJoOQ==',
      ],
    ]
      .map(
        ([symbol, label, value, href]) =>
          '<a class="ox-row" target="_blank" rel="noopener noreferrer" href="' +
          href +
          '">' +
          icon(symbol) +
          '<span><small>' +
          label +
          '</small>' +
          value +
          '</span>' +
          icon('arrow-up-right') +
          '</a>',
      )
      .join('') +
    '</div>'
  );
}
const screens = {
  home,
  catalog: () =>
    '<div class="ox-padded"><div class="ox-section"><h1>Все услуги</h1></div>' + catalog(true) + '</div>',
  detail: details,
  form: requestForm,
  success,
  orders: myOrders,
  contacts,
};
function render(scroll = 0) {
  const isHome = page === 'home';
  back.innerHTML = icon(isHome ? 'clipboard-list' : 'arrow-left');
  back.setAttribute('aria-label', isHome ? 'Мои заявки' : 'Назад');
  back.dataset.go = isHome ? 'orders' : 'back';
  if (isHome) tg?.BackButton?.hide();
  else tg?.BackButton?.show();
  body.innerHTML = '<div class="ox-in">' + screens[page]() + '</div>';
  const form = root.querySelector('#ox-form');
  if (form) {
    for (const [name, value] of Object.entries(draft)) form.elements.namedItem(name).value = value;
    form.addEventListener('submit', submit);
  }
  const button = page === 'form' ? 'Отправить заявку' : page === 'success' ? 'На главную' : 'Оставить заявку';
  foot.innerHTML = '<button class="ox-cta" data-go="primary">' + button + icon('arrow-right') + '</button>';
  body.scrollTop = scroll;
}
function go(destination, choice = selected) {
  history.push({ page, selected, scroll: body.scrollTop });
  page = destination;
  selected = choice;
  render();
}
function goHome() {
  history = [];
  page = 'home';
  render();
}
function overlay(show) {
  bar.inert = body.inert = foot.inert = show;
}
function openSheet(type, order) {
  const menu = type === 'menu';
  let title, content;
  if (type === 'cancel') {
    title = 'Отменить заявку №' + order.id + '?';
    content =
      '<div class="ox-confirm-info">' +
      '<div><strong>' +
      escapeText(order.service) +
      '</strong><p class="ox-muted">' +
      escapeText(order.car) +
      '</p></div></div>' +
      '<p class="ox-muted">Заявка останется в истории со статусом «Отменена».</p>' +
      '<button class="ox-keep" data-go="dismiss">Оставить как есть</button>' +
      '<button class="ox-confirm" data-go="confirm-cancel" data-order="' +
      order.id +
      '">Да, отменить</button>';
  } else if (menu) {
    title = 'Меню';
    content =
      row('home', 'house', 'Главная') +
      row('catalog', 'layout-grid', 'Все услуги') +
      row('orders', 'clipboard-list', 'Мои заявки') +
      row('contacts', 'map-pin', 'Контакты');
  } else {
    title = 'Выберите услугу';
    content = services
      .map(
        ([label, full], index) =>
          '<button class="ox-row ox-pick" data-pick="' +
          index +
          '">' +
          thumb(index, true) +
          full +
          (page === 'form' && selected === index
            ? '<span class="ox-active">' + icon('check') + '</span>'
            : '') +
          '</button>',
      )
      .join('');
  }
  sheetTrigger = document.activeElement;
  sheet.setAttribute('aria-label', title);
  sheet.innerHTML =
    '<div class="ox-sheethead"><h2>' +
    title +
    '</h2><button class="ox-icon" data-go="dismiss" aria-label="Закрыть">' +
    icon('x') +
    '</button></div>' +
    content;
  shade.hidden = false;
  tg?.BackButton?.show();
  overlay(true);
  more.setAttribute('aria-expanded', String(menu));
  sheet.scrollTop = 0;
  sheet.querySelector('button').focus({ preventScroll: true });
}
function closeSheet() {
  if (shade.hidden) return;
  shade.hidden = true;
  if (page === 'home') tg?.BackButton?.hide();
  overlay(false);
  more.setAttribute('aria-expanded', 'false');
  sheetTrigger?.focus({ preventScroll: true });
}
function goBack() {
  if (busy) return;
  if (!shade.hidden) return closeSheet();
  if (page === 'home') {
    tg?.close();
    return;
  }
  const last = history.pop();
  if (!last || page === 'success') return goHome();
  page = last.page;
  selected = last.selected;
  render(last.scroll);
}
function submit(event) {
  event?.preventDefault();
  const form = root.querySelector('#ox-form');
  if (!form) return;
  for (const key of Object.keys(draft)) {
    const field = form.elements.namedItem(key);
    draft[key] = field.value.trim();
    field.removeAttribute('aria-invalid');
  }
  const digits = draft.phone.replace(/\D/g, '');
  const problems = [
    [draft.car.length < 2, 'car', 'Укажите марку и модель автомобиля.'],
    [!/^\p{L}[\p{L}’'\-]*(?:\s+\p{L}[\p{L}’'\-]*)+$/u.test(draft.name), 'name', 'Укажите имя и фамилию.'],
    [
      !/^[+\d\s().-]+$/.test(draft.phone) || digits.length < 10 || digits.length > 15,
      'phone',
      'Проверьте номер телефона.',
    ],
  ];
  const issue = problems.find((item) => item[0]);
  if (issue) {
    const [, key, message] = issue;
    const alert = form.querySelector('.ox-alert');
    alert.textContent = message;
    alert.hidden = false;
    const field = form.elements.namedItem(key);
    field.setAttribute('aria-invalid', 'true');
    field.focus();
    return;
  }
  return perform(async () => {
    // Reuse the same key on a network retry, but treat edited forms as new requests.
    const fingerprint = JSON.stringify([draft, selected, attachedPhoto]);
    if (pendingSubmission?.fingerprint !== fingerprint) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      const key = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
      pendingSubmission = { fingerprint, key };
    }
    const photo = await compressPhoto(attachedPhoto);
    const order = await request('', { ...draft, service: selected + 1, key: pendingSubmission.key, photo });
    orders = [order];
    pendingSubmission = undefined;
    removePhoto();
    history = [];
    page = 'success';
    render();
    tg?.HapticFeedback?.notificationOccurred('success');
  }, 'Отправляем заявку…');
}
function removePhoto() {
  if (attachedPhoto) URL.revokeObjectURL(attachedPhoto);
  attachedPhoto = '';
}
function updateAttachment() {
  root.querySelector('#ox-attachment').innerHTML = attachment();
}
root.addEventListener('input', (event) => {
  const input = event.target;
  if (input.matches('.ox-range')) {
    split = Number(input.value);
    input.parentElement.style.setProperty('--split', split + '%');
  } else if (input.matches('.ox-field input')) {
    draft[input.name] = input.value;
    input.removeAttribute('aria-invalid');
    root.querySelector('.ox-alert').hidden = true;
  }
});
root.addEventListener('change', (event) => {
  if (event.target.id !== 'ox-file') return;
  const file = event.target.files[0];
  if (!file || !file.type.startsWith('image/')) return;
  removePhoto();
  attachedPhoto = URL.createObjectURL(file);
  updateAttachment();
});
root.addEventListener('click', (event) => {
  if (event.target === shade) return closeSheet();
  const target = event.target.closest('button');
  if (!target) return;
  const { go: action, service, pick } = target.dataset;
  closeSheet();
  if (service !== undefined) return go('detail', Number(service));
  if (pick !== undefined) {
    if (page !== 'form') return go('form', Number(pick));
    selected = Number(pick);
    render();
    return;
  }
  switch (action) {
    case 'dismiss':
      return;
    case 'cancel':
    case 'confirm-cancel': {
      const order = orders.find((item) => item.id === Number(target.dataset.order));
      if (!order || order.cancelled || order.completed) return;
      if (action === 'cancel') return openSheet('cancel', order);
      return perform(async () => {
        const result = await request('/' + order.id + '/cancel', {});
        order.cancelled = true;
        order.status = result.status;
        render(body.scrollTop);
        showNotice('Заявка №' + order.id + ' отменена.');
      }, 'Отменяем заявку…');
    }
    case 'orders':
      return showOrders();
    case 'back':
      return goBack();
    case 'home':
      return goHome();
    case 'menu':
    case 'pick':
      return openSheet(action);
    case 'remove-photo':
      removePhoto();
      updateAttachment();
      return;
    case 'primary':
      if (page === 'form') return submit();
      if (page === 'success') return goHome();
      if (page === 'detail') return go('form');
      return openSheet('pick');
    default:
      if (screens[action] && page !== action) go(action);
  }
});
root.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') goBack();
});
more.innerHTML = icon('ellipsis');
tg?.BackButton?.onClick(goBack);
render();
tg?.ready();
tg?.expand();
