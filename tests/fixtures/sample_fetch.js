const API_BASE = '/api/v1';

fetch('/api/users');
fetch(API_BASE + '/orders');

window.fetch('/api/profile', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer x' },
    body: { name: 'a', email: 'b' }
});

const id = 42;
fetch(`/api/posts/${id}/comments`);
