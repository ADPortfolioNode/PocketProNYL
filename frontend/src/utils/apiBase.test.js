import getApiBase, { isPrivateLanHostname } from './apiBase';

const setHostname = (hostname) => {
  Object.defineProperty(window, 'location', {
    value: { hostname, protocol: 'http:', port: '3002', search: '' },
    configurable: true,
  });
};

afterEach(() => {
  delete process.env.REACT_APP_API_BASE;
});

test('private LAN hostnames are recognised, others are not', () => {
  ['192.168.1.169', '10.0.0.5', '172.16.0.2', '172.31.255.1'].forEach((h) =>
    expect(isPrivateLanHostname(h)).toBe(true));
  ['127.0.0.1', 'localhost', '172.32.0.1', '8.8.8.8', ''].forEach((h) =>
    expect(isPrivateLanHostname(h)).toBe(false));
});

test('WiFi link: private-LAN origin always same-origin, baked env ignored', () => {
  process.env.REACT_APP_API_BASE = 'http://127.0.0.1:5002';
  setHostname('192.168.1.169');
  expect(getApiBase()).toBe('');
  process.env.REACT_APP_API_BASE = 'http://192.168.1.99:5002';
  setHostname('10.0.0.5');
  expect(getApiBase()).toBe('');
});

test('loopback origin keeps explicit env, empty env stays same-origin', () => {
  setHostname('127.0.0.1');
  process.env.REACT_APP_API_BASE = 'http://127.0.0.1:5002/';
  expect(getApiBase()).toBe('http://127.0.0.1:5002');
  delete process.env.REACT_APP_API_BASE;
  expect(getApiBase()).toBe('');
});
