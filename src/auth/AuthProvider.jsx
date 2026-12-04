import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

const Context = createContext(null);
const TX = 'pivonauta.oidc.transaction';
const SESSION = 'pivonauta.oidc.session';
const domain = import.meta.env.VITE_AUTH0_DOMAIN || '';
const clientId = import.meta.env.VITE_AUTH0_CLIENT_ID || '';
const audience = import.meta.env.VITE_AUTH0_AUDIENCE || '';
const enabled = !!(domain && clientId && audience) && /^[a-zA-Z0-9.-]+$/.test(domain);
const issuer = enabled ? 'https://' + domain + '/' : '';
const callback = () => location.origin + location.pathname;
const b64 = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - s.length % 4) % 4)), x => x.charCodeAt(0));
const decode = s => JSON.parse(new TextDecoder().decode(b64(s)));
const random = n => Array.from(crypto.getRandomValues(new Uint8Array(n)), v => v.toString(16).padStart(2, '0')).join('');
const safeRoute = v => typeof v === 'string' && /^\/(?!\/)[\w/?=&.%+-]*$/.test(v) ? v : '/workspace';
async function challenge(verifier) {
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  return btoa(String.fromCharCode(...new Uint8Array(hash))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
async function verifyIdToken(token, nonce) {
  const [head, payload, signature] = token.split('.');
  if (!head || !payload || !signature) throw Error('ID token inválido');
  const header = decode(head), claims = decode(payload);
  if (header.alg !== 'RS256' || !header.kid || claims.iss !== issuer || claims.aud !== clientId ||
      claims.nonce !== nonce || typeof claims.exp !== 'number' || claims.exp * 1000 <= Date.now()) {
    throw Error('Identidade OIDC inválida');
  }
  const response = await fetch(issuer + '.well-known/jwks.json');
  if (!response.ok) throw Error('Não foi possível validar a assinatura OIDC');
  const { keys = [] } = await response.json();
  const jwk = keys.find(k => k.kid === header.kid && k.kty === 'RSA' && (!k.use || k.use === 'sig'));
  if (!jwk) throw Error('Chave OIDC não encontrada');
  const key = await crypto.subtle.importKey('jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
  if (!await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64(signature), new TextEncoder().encode(head + '.' + payload))) {
    throw Error('Assinatura OIDC inválida');
  }
  return claims.sub;
}
function discard() { sessionStorage.removeItem(SESSION); }
export function AuthProvider({ children }) {
  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState('');
  const login = useCallback(async (route = location.hash.slice(1) || '/workspace') => {
    if (!enabled) { setError('Auth0 não configurado neste ambiente'); return; }
    const tx = { state: random(24), nonce: random(24), verifier: random(32), route: safeRoute(route) };
    sessionStorage.setItem(TX, JSON.stringify(tx));
    const url = new URL(issuer + 'authorize');
    Object.entries({ response_type: 'code', client_id: clientId, redirect_uri: callback(),
      scope: 'openid profile email', audience, state: tx.state, nonce: tx.nonce,
      code_challenge_method: 'S256', code_challenge: await challenge(tx.verifier) })
      .forEach(([k, v]) => url.searchParams.set(k, v));
    location.assign(url.toString());
  }, []);
  const logout = useCallback(() => {
    discard(); setSession(null);
    if (enabled) {
      const url = new URL(issuer + 'v2/logout');
      url.searchParams.set('client_id', clientId);
      url.searchParams.set('returnTo', callback());
      location.assign(url.toString());
    }
  }, []);
  const getAccessToken = useCallback(async () => {
    const active = JSON.parse(sessionStorage.getItem(SESSION) || 'null');
    if (!active || active.expires <= Date.now() + 15000) {
      discard(); setSession(null); throw Error('Sessão expirada. Entre novamente.');
    }
    return active.token;
  }, []);
  useEffect(() => {
    if (!enabled) { setLoading(false); return; }
    let stopped = false;
    const init = async () => {
      try {
        const params = new URLSearchParams(location.search);
        if (params.has('code') || params.has('error')) {
          const tx = JSON.parse(sessionStorage.getItem(TX) || 'null');
          sessionStorage.removeItem(TX);
          history.replaceState({}, '', callback() + '#/');
          if (params.has('error')) throw Error('Login cancelado ou recusado');
          if (!tx || params.get('state') !== tx.state) throw Error('Estado de login inválido');
          const response = await fetch(issuer + 'oauth/token', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ grant_type: 'authorization_code', client_id: clientId,
              code: params.get('code'), code_verifier: tx.verifier, redirect_uri: callback() }),
          });
          if (!response.ok) throw Error('Falha na troca do código OIDC');
          const tokens = await response.json();
          if (typeof tokens.access_token !== 'string' || typeof tokens.id_token !== 'string' ||
              !Number.isFinite(tokens.expires_in) || tokens.expires_in <= 0) throw Error('Resposta OIDC inválida');
          const sub = await verifyIdToken(tokens.id_token, tx.nonce);
          const identity = await fetch('/api/v1/auth/me', { headers: { Authorization: 'Bearer ' + tokens.access_token } });
          if (!identity.ok) throw Error('API recusou o token');
          const user = await identity.json();
          if (user.sub !== sub) throw Error('Identidade inconsistente');
          const active = { token: tokens.access_token, expires: Date.now() + tokens.expires_in * 1000, user };
          sessionStorage.setItem(SESSION, JSON.stringify(active));
          if (!stopped) setSession(active);
          history.replaceState({}, '', callback() + '#' + safeRoute(tx.route));
          window.dispatchEvent(new HashChangeEvent('hashchange'));
        } else {
          const active = JSON.parse(sessionStorage.getItem(SESSION) || 'null');
          if (active && active.expires > Date.now() + 15000) {
            const resp = await fetch('/api/v1/auth/me', { headers: { Authorization: 'Bearer ' + active.token } });
            if (resp.ok) { if (!stopped) setSession({ ...active, user: await resp.json() }); }
            else discard();
          } else discard();
        }
      } catch (e) { discard(); if (!stopped) setError(e.message || 'Erro de autenticação'); }
      finally { if (!stopped) setLoading(false); }
    };
    void init();
    return () => { stopped = true; };
  }, []);
  const value = useMemo(() => ({ user: session?.user || null, isAuthenticated: !!session,
    loading, error, enabled, login, logout, getAccessToken }), [session, loading, error, login, logout, getAccessToken]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
export function useAuth() {
  const value = useContext(Context);
  if (!value) throw Error('AuthProvider ausente');
  return value;
}
