const ROUTES = Object.freeze({
    user: '/api/user',
    login: '/api/auth/login',
    logout: '/api/auth/logout',
});

const API = {
    v1: {
        items: '/api/v1/items',
        item: '/api/v1/item',
    },
};

fetch(ROUTES.user);
fetch(ROUTES['login']);
axios.get(API.v1.items);

const kind = window.something;
fetch(ROUTES[kind]);
