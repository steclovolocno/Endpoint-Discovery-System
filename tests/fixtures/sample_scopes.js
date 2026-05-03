const TOP_BASE = '/api';

function loadUsers() {
    const path = TOP_BASE + '/users';
    return fetch(path);
}

function loadOrders() {
    const SECTION = '/orders';
    return fetch(TOP_BASE + SECTION);
}

const handler = (id) => {
    const SUB = '/comments';
    return fetch(`${TOP_BASE}/posts/${id}${SUB}`);
};
