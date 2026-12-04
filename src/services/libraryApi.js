/** Authenticated library REST client. Access control is enforced by FastAPI. */
export class LibraryApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}
export async function libraryRequest(path, { token, method = 'GET', data, revision } = {}) {
  const headers = { Authorization: 'Bearer ' + await token() };
  if (data !== undefined) headers['Content-Type'] = 'application/json';
  if (revision !== undefined) headers['If-Match'] = '"' + revision + '"';
  let response;
  try {
    response = await fetch('/api/v1' + path, {
      method, headers, body: data === undefined ? undefined : JSON.stringify(data),
    });
  } catch {
    throw new LibraryApiError('Não foi possível conectar à biblioteca na nuvem.', 0);
  }
  if (response.status === 204) return null;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new LibraryApiError(typeof body.detail === 'string' ? body.detail : 'Falha na biblioteca (' + response.status + ')', response.status);
  }
  return body;
}
export const bootstrapAccount = token => libraryRequest('/account/bootstrap', { token, method: 'POST' });
export const listCloudModels = (token, scope = 'all', query = '', offset = 0) => {
  const params = new URLSearchParams({ scope, q: query, offset: String(offset), limit: '30' });
  return libraryRequest('/library/models?' + params.toString(), { token });
};
export const createCloudModel = (token, model, sourceId) => libraryRequest('/library/models', {
  token, method: 'POST', data: { model, ...(sourceId ? { source_id: sourceId } : {}) },
});
export const updateCloudModel = (token, id, model, revision) => libraryRequest('/library/models/' + encodeURIComponent(id), {
  token, method: 'PUT', data: { model }, revision,
});
export const deleteCloudModel = (token, id) => libraryRequest('/library/models/' + encodeURIComponent(id), { token, method: 'DELETE' });
export const copyCloudModel = (token, id) => libraryRequest('/library/models/' + encodeURIComponent(id) + '/copies', { token, method: 'POST' });
export const shareCloudModel = (token, id, email, permission) => libraryRequest('/library/models/' + encodeURIComponent(id) + '/shares', {
  token, method: 'POST', data: { email, permission },
});
export const listCloudShares = (token, id) => libraryRequest('/library/models/' + encodeURIComponent(id) + '/shares', { token });
export const removeCloudShare = (token, id, userId) => libraryRequest('/library/models/' + encodeURIComponent(id) + '/shares/' + encodeURIComponent(userId), {
  token, method: 'DELETE',
});
export const updateCloudShare = (token, id, userId, permission) => libraryRequest('/library/models/' + encodeURIComponent(id) + '/shares/' + encodeURIComponent(userId), {
  token, method: 'PATCH', data: { permission },
});
