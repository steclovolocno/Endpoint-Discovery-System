var BASE = '/api/v2';
var SECTION = '/users';

fetch(BASE + SECTION + '/list');

var parts = ['/api', 'v3', 'records'];
fetch(parts.join('/'));

const userId = 'u1';
fetch(`${BASE}/orders/${userId}`);
