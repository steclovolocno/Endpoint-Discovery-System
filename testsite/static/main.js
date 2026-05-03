/* ============================================================
 * Endpoint Collector — JS test bundle
 * 55 уникальных JS-тестов, каждый помечен // J###.
 * Все тесты намеренно "мертвы" (никто их не запускает) —
 * нужны только их статически распознаваемые URL.
 * ============================================================ */

/* ---------- fetch (5) ---------- */

// J001: простой fetch с относительным путём
fetch('/api/j001/simple');

// J002: fetch с явным методом POST в опциях
fetch('/api/j002/with-method', { method: 'POST', body: JSON.stringify({ a: 1 }) });

// J003: fetch с query-параметрами в URL
fetch('/api/j003/with-query?id=42&name=test');

// J004: window.fetch
window.fetch('/api/j004/window-fetch');

// J005: self.fetch
self.fetch('/api/j005/self-fetch');

/* ---------- XMLHttpRequest (4) ---------- */

// J006: классический GET через xhr.open
var x6 = new XMLHttpRequest();
x6.open('GET', '/api/j006/xhr-get');
x6.send();

// J007: POST с заголовками
var x7 = new XMLHttpRequest();
x7.open('POST', '/api/j007/xhr-post');
x7.setRequestHeader('Content-Type', 'application/json');
x7.send('{}');

// J008: XMLHttpRequest присваивается в обычное присваивание (не объявление)
var x8;
x8 = new XMLHttpRequest();
x8.open('PUT', '/api/j008/xhr-put');
x8.send();

// J009: HEAD-метод
var x9 = new XMLHttpRequest();
x9.open('HEAD', '/api/j009/xhr-head');
x9.send();

/* ---------- axios базовый (6) ---------- */

// J010: axios.get
axios.get('/api/j010/axios-get');

// J011: axios.post с body и кастомным headers
axios.post('/api/j011/axios-post', { name: 'a' }, { headers: { 'X-Token': 't' } });

// J012: axios({ url, method, params, data, headers }) — объектная форма
axios({
    url: '/api/j012/axios-obj',
    method: 'PUT',
    params: { v: 1 },
    data: { id: 7 },
    headers: { 'Content-Type': 'application/json' }
});

// J013: axios.put
axios.put('/api/j013/axios-put', { value: true });

// J014: axios.delete с числом в пути
axios.delete('/api/j014/axios-delete/42');

// J015: axios.patch
axios.patch('/api/j015/axios-patch', { changed: true });

/* ---------- axios.create + instance (4) ---------- */

// J016: axios.create с baseURL — instance.get
const apiInternal = axios.create({
    baseURL: '/api/internal/v1',
    headers: { 'Authorization': 'Bearer xxx', 'X-Client': 'web' }
});
apiInternal.get('/users');

// J017: instance.post с дополнительными per-call headers
apiInternal.post('/orders', { item: 1 }, { headers: { 'X-Trace': 'tr' } });

// J018: instance с абсолютным baseURL
const apiExternal = axios.create({ baseURL: 'https://api.external.example.test/v1' });
apiExternal.get('/things?page=1');

// J019: instance({ url, method }) — объектная форма на инстансе
apiInternal({ url: '/legacy', method: 'DELETE' });

/* ---------- ky / got (4) ---------- */

// J020: ky.create({ prefixUrl }) + GET
const kyHttp = ky.create({ prefixUrl: 'https://ky.example.test/v1' });
kyHttp.get('users');

// J021: ky.post с json и searchParams
kyHttp.post('items', { json: { name: 1 }, searchParams: { id: 7, tag: 'x' } });

// J022: got.extend({ prefixUrl }) + put
const gotHttp = got.extend({ prefixUrl: '/svc' });
gotHttp.put('records/1', { json: { x: 1 } });

/* ---------- jQuery (5) ---------- */

// J023: $.ajax
$.ajax({
    url: '/api/j024/ajax',
    type: 'POST',
    headers: { 'X-Custom': '1' },
    data: { foo: 'bar' }
});

// J024: $.get с query-data
$.get('/api/j025/get', { id: 7 });

// J025: $.post
$.post('/api/j026/post', { name: 'n' });

// J026: $.getJSON
$.getJSON('/api/j027/json');

// J027: jQuery.ajax — альтернативный host
jQuery.ajax({ url: '/api/j028/jq-host', method: 'PATCH' });

/* ---------- Angular $http (3) ---------- */

// J029: $http.get
$http.get('/api/j029/ng-get');

// J030: $http.post
$http.post('/api/j030/ng-post', { id: 1, name: 'x' });

// J031: $http.delete
$http.delete('/api/j031/ng-delete/77');

/* ---------- URL constructions (5) ---------- */

// J032: new URL(path, base) и use в fetch
const j032base = 'https://urls.example.test';
fetch(new URL('/api/j032/url-construct', j032base));

// J033: fetch(new Request(url, opts))
const j033path = '/api/j033/request-object';
fetch(new Request(j033path, { method: 'DELETE' }));

// J034: String#replace на статическом шаблоне
const j034tmpl = '/api/j034/users/{id}/details';
fetch(j034tmpl.replace('{id}', '42'));

// J035: URLSearchParams.toString() в URL через concat
const j035qs = new URLSearchParams({ include: 'roles', active: 'true', page: String(1) });
fetch('/api/j035/search?' + j035qs.toString());

// J036: String() и Number() обёртки в template literal
const j036id = Number(99);
fetch(`/api/j036/items/${String(j036id)}/info`);

/* ---------- Conditional / Logical (4) ---------- */

// J037: тернарный оператор прямо в fetch
const j037prod = true;
fetch(j037prod ? '/api/j037/prod-feed' : '/api/j037/staging-feed');

// J038: || fallback
const j038custom = '';
fetch(j038custom || '/api/j038/fallback');

// J039: тернарка через переменную (string_set в const)
const j039sel = j037prod ? '/api/j039/branch-a' : '/api/j039/branch-b';
fetch(j039sel);

// J040: && с возможной строкой (LogicalExpression)
const j040feature = true;
const j040url = j040feature && '/api/j040/feature-on';
axios.get(j040url);

/* ---------- Scope: function / arrow / IIFE (4) ---------- */

// J041: const внутри обычной функции
function loadJ041() {
    const path = '/api/j041/inside-function';
    fetch(path);
}

// J042: const внутри стрелочной функции
const loadJ042 = () => {
    const path = '/api/j042/inside-arrow';
    return fetch(path);
};

// J043: вложенные функции, константа во внешнем scope
function outerJ043() {
    const PREFIX = '/api/j043';
    function inner() {
        fetch(PREFIX + '/nested');
    }
    return inner();
}

// J044: IIFE с локальной константой
(function () {
    const URL_J044 = '/api/j044/iife';
    fetch(URL_J044);
})();

/* ---------- Object routes (5) ---------- */

const ROUTES_J045 = {
    user: '/api/j045/user',
    orders: '/api/j045/orders',
    admin: { audit: '/api/j045/admin/audit' }
};

// J045: ROUTES.user
fetch(ROUTES_J045.user);

// J046: вложенный ROUTES.admin.audit
fetch(ROUTES_J045.admin.audit);

// J047: computed string literal: ROUTES['orders']
fetch(ROUTES_J045['orders']);

// J048: Object.freeze({...}) разворачивается
const FROZEN_J048 = Object.freeze({
    list: '/api/j048/frozen/list',
    item: '/api/j048/frozen/item'
});
fetch(FROZEN_J048.list);

// J049: ROUTES[unknownKey] — должен дать union всех значений
const j049key = window.kindFromQuery;
fetch(ROUTES_J045[j049key]);

/* ---------- Template / concat / join (4) ---------- */

// J050: концатенация трёх строк через +
const J050_BASE = '/api/j050';
const J050_SECTION = '/items';
fetch(J050_BASE + J050_SECTION + '/list');

// J051: template literal с числом
const j051id = 'u1';
fetch(`/api/j051/users/${j051id}/profile`);

// J052: ['/a','b','c'].join('/')
fetch(['/api/j052', 'segment', 'final'].join('/'));

// J053: вложенный тернарник внутри template literal
const j053env = 'prod';
fetch(`/api/j053/${j053env === 'prod' ? 'live' : 'test'}/data`);

/* ---------- WebSocket / EventSource (3) ---------- */

// J054: new WebSocket абсолютный wss://
new WebSocket('wss://ws.example.test/realtime/socket');

// J055: new EventSource (относительный)
new EventSource('/api/j055/sse/events');

// J056: WebSocket с template literal и переменной — оба возможных значения
const j056region = window.region || 'eu';
new WebSocket(`wss://${j056region}.example.test/feed`);
