/* Тесты block-scope для shadowing.
 * Все случаи: const/let внутри { } должны затенять внешние.
 */

// 1) shadowing в if-блоке
const url1 = '/api/outer-url1';
if (true) {
    const url1 = '/api/inner-url1';
    fetch(url1);
}
fetch(url1);

// 2) shadowing в else-блоке
const url2 = '/api/outer-url2';
if (false) {
    /* not used */
} else {
    const url2 = '/api/inner-url2-else';
    fetch(url2);
}

// 3) shadowing в catch — параметр e не должен ломать внешние
const targetUrl = '/api/target';
try {
    fetch(targetUrl);
} catch (e) {
    const targetUrl = '/api/recovery';
    fetch(targetUrl);
}

// 4) var НЕ создаёт block-scope, поднимается в function-scope
function withVar() {
    if (true) {
        var x = '/api/var-hoisted';
    }
    fetch(x);
}
withVar();

// 5) shadowing внутри функции — params должны затеняться let
function withShadow(p) {
    {
        const p = '/api/shadowed-param';
        fetch(p);
    }
}
withShadow('/api/from-arg');

// 6) ROUTES объект, затенённый внутри блока
const ROUTES = { home: '/api/home', admin: '/api/admin-outer' };
fetch(ROUTES.home);
{
    const ROUTES = { admin: '/api/admin-shadow' };
    fetch(ROUTES.admin);
}
fetch(ROUTES.admin);
