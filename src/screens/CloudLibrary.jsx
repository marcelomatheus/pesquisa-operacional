import { useCallback, useEffect, useState } from 'react';
import { Cloud, Copy, ExternalLink, RefreshCw, Share2, Trash2, Upload } from 'lucide-react';
import { useAuth } from '../auth/AuthProvider';
import { listSavedModels } from '../services/storage';
import { bootstrapAccount, listCloudModels, deleteCloudModel, copyCloudModel, shareCloudModel,
  createCloudModel, listCloudShares, removeCloudShare, updateCloudShare } from '../services/libraryApi';

export function CloudLibrary({ onOpenCloudModel, onSaveCloudCurrent, refreshVersion }) {
  const { isAuthenticated, loading: authLoading, getAccessToken } = useAuth();
  const [items, setItems] = useState([]);
  const [scope, setScope] = useState('all');
  const [query, setQuery] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [sharing, setSharing] = useState(null);
  const [shares, setShares] = useState([]);
  const [email, setEmail] = useState('');
  const [permission, setPermission] = useState('view');

  const refresh = useCallback(async () => {
    if (!isAuthenticated) return;
    setLoading(true);
    try {
      await bootstrapAccount(getAccessToken);
      const response = await listCloudModels(getAccessToken, scope, query, 0);
      setItems(response.items);
      setHasMore(response.has_more);
      setError('');
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }, [isAuthenticated, getAccessToken, scope, query]);

  useEffect(() => { void refresh(); }, [refresh, refreshVersion]);

  const execute = async (task, success) => {
    setLoading(true); setError(''); setNotice('');
    try {
      await task();
      setNotice(success);
      await refresh();
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  };

  const openShare = async item => {
    setSharing(item);
    setShares([]);
    setEmail('');
    try { setShares((await listCloudShares(getAccessToken, item.id)).items); }
    catch (e) { setError(e.message); }
  };

  const importLocal = async () => {
    const local = await listSavedModels();
    if (!local.length) { setNotice('Nenhum modelo local para importar.'); return; }
    await execute(async () => {
      let count = 0;
      for (const item of local) {
        // Keep local backup; source_id provides idempotency across repeated imports.
        const { saved_at, ...model } = item;
        await createCloudModel(getAccessToken, { ...model, schema_version: 1 }, 'local:' + item.id);
        count++;
      }
      setNotice(count + ' modelos locais processados. Os originais foram preservados.');
    }, 'Importação concluída. Os originais locais foram preservados.');
  };

  if (authLoading) return <section className="cloud-library" role="status">Verificando conta…</section>;
  if (!isAuthenticated) return <section className="cloud-library">
    <h2><Cloud size={20}/> Biblioteca na nuvem</h2>
    <p>Entre na sua conta para salvar modelos entre dispositivos e compartilhá-los com outros usuários.</p>
  </section>;
  return <section className="cloud-library">
    <header className="cloud-library__header">
      <div><h2><Cloud size={20}/> Biblioteca na nuvem</h2><p>Modelos privados e compartilhados com sua conta.</p></div>
      <div className="cloud-library__actions">
        <button disabled={loading} onClick={() => execute(onSaveCloudCurrent, 'Modelo salvo na nuvem.')}><Cloud size={15}/> Salvar modelo ativo</button>
        <button disabled={loading} onClick={importLocal}><Upload size={15}/> Importar modelos locais</button>
        <button disabled={loading} onClick={refresh} aria-label="Atualizar modelos"><RefreshCw size={16}/></button>
      </div>
    </header>
    <label className="cloud-library__search">Buscar modelos na nuvem <input value={query} onChange={e => setQuery(e.target.value)} maxLength={120} placeholder="Nome do modelo…"/></label>
    <div className="cloud-library__filters">
      {[[ 'all', 'Todos' ], [ 'mine', 'Meus modelos' ], [ 'shared', 'Compartilhados comigo' ]].map(([value,label]) =>
        <button key={value} aria-pressed={scope === value} className={scope === value ? 'is-active' : ''} onClick={() => setScope(value)}>{label}</button>)}
    </div>
    {error && <p className="import-error" role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {loading && <p role="status">Sincronizando biblioteca…</p>}
    <div className="cloud-library__grid">
      {items.map(item => <article className="cloud-library__card" key={item.id}>
        <small>{item.permission === 'owner' ? 'MEU MODELO' : item.permission === 'edit' ? 'COMPARTILHADO · EDIÇÃO' : 'COMPARTILHADO · LEITURA'}</small>
        <h3>{item.model.name}</h3>
        <p>{item.model.sense === 'min' ? 'Minimização' : 'Maximização'} · {item.model.variables.length} variáveis · {item.model.constraints.length} restrições</p>
        <div className="cloud-library__actions">
          <button onClick={() => onOpenCloudModel(item)}><ExternalLink size={14}/> Abrir</button>
          <button disabled={loading} onClick={() => execute(() => copyCloudModel(getAccessToken, item.id), 'Cópia criada.') } title="Duplicar"><Copy size={14}/></button>
          {item.permission === 'owner' && <>
            <button onClick={() => openShare(item)} title="Compartilhar"><Share2 size={14}/></button>
            <button disabled={loading} onClick={() => { if (window.confirm('Excluir este modelo da nuvem?')) void execute(() => deleteCloudModel(getAccessToken, item.id), 'Modelo excluído.'); }} title="Excluir"><Trash2 size={14}/></button>
          </>}
        </div>
      </article>)}
    </div>
    {!loading && !items.length && <p>Nenhum modelo nesta categoria.</p>}
    {hasMore && <button disabled={loading} onClick={async () => {
      setLoading(true);
      try {
        const page = await listCloudModels(getAccessToken, scope, query, items.length);
        setItems(current => [...current, ...page.items]);
        setHasMore(page.has_more);
      } catch (e) { setError(e.message); }
      finally { setLoading(false); }
    }}>Carregar mais modelos</button>}
    {sharing && <div className="cloud-share-backdrop" role="presentation" onMouseDown={() => setSharing(null)}>
      <section className="cloud-share-dialog" role="dialog" aria-modal="true" aria-label="Compartilhamento" onMouseDown={e => e.stopPropagation()}>
        <h3>Compartilhar “{sharing.model.name}”</h3>
        {error && <p role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        <p>O destinatário precisa ter uma conta com e-mail verificado no Pivônauta.</p>
        <form onSubmit={e => {
          e.preventDefault();
          void execute(async () => {
            await shareCloudModel(getAccessToken, sharing.id, email.trim(), permission);
            setShares((await listCloudShares(getAccessToken, sharing.id)).items);
            setEmail('');
          }, 'Compartilhamento criado.');
        }}>
          <label>E-mail do destinatário<input required type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="usuario@exemplo.com"/></label>
          <label>Permissão<select value={permission} onChange={e => setPermission(e.target.value)}>
            <option value="view">Visualizar</option><option value="edit">Editar</option></select></label>
          <button type="submit" disabled={loading}>Conceder acesso</button>
        </form>
        <h4>Acessos atuais</h4>
        {shares.map(share => <div key={share.user_id} className="cloud-share-row">
          <span>{share.email} ({share.name})</span>
          <select aria-label={'Permissão de ' + share.email} value={share.permission}
            onChange={e => void execute(async () => {
              await updateCloudShare(getAccessToken, sharing.id, share.user_id, e.target.value);
              setShares((await listCloudShares(getAccessToken, sharing.id)).items);
            }, 'Permissão atualizada.')}>
            <option value="view">Leitura</option><option value="edit">Edição</option>
          </select>
          <button onClick={() => void execute(async () => {
            await removeCloudShare(getAccessToken, sharing.id, share.user_id);
            setShares((await listCloudShares(getAccessToken, sharing.id)).items);
          }, 'Acesso revogado.')}>Revogar</button>
        </div>)}
        <button onClick={() => setSharing(null)}>Fechar</button>
      </section>
    </div>}
  </section>;
}
