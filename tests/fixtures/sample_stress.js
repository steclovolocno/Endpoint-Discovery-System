const ENV = {
  API_HOST: "https://example.com",
  API_PREFIX: "/api",
  VERSION: "v2"
};

const ROUTES = {
  users: "/users",
  orders: "/orders",
  admin: {
    audit: "/admin/audit"
  }
};

const token = "test-token";
const userId = 42;
const isAdmin = true;
const action = "details";

const api = axios.create({
  baseURL: ENV.API_HOST + ENV.API_PREFIX + "/" + ENV.VERSION,
  headers: {
    "Authorization": "Bearer " + token,
    "X-Client": "web-panel"
  }
});

const query = new URLSearchParams({
  include: "roles",
  active: "true",
  page: String(1)
});

const selectedRoute = isAdmin
  ? ROUTES.admin.audit
  : ROUTES.users;

const endpoint =
  selectedRoute +
  "/" +
  userId +
  "/" +
  action +
  "?" +
  query.toString();

api.post(endpoint, {
  user_id: userId,
  action: action,
  meta: {
    source: "dashboard",
    debug: false
  }
}, {
  headers: {
    "Content-Type": "application/json",
    "X-Request-ID": "req-" + userId
  }
});
