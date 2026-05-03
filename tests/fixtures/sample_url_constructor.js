const base = 'https://example.test';
const u1 = new URL('/api/users', base);
fetch(u1);

fetch(new URL('/api/orders', 'https://example.test'));

const path = '/api/items/42';
fetch(new Request(path, { method: 'DELETE' }));

const tmpl = '/api/users/{id}/comments';
fetch(tmpl.replace('{id}', '42'));
