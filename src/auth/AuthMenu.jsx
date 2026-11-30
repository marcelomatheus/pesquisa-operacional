import { LogIn, LogOut, ShieldCheck } from 'lucide-react';
import { useAuth } from './AuthProvider';
export function AuthMenu() {
  const { isAuthenticated, user, login, logout, loading, error, enabled } = useAuth();
  return <div className="auth-menu">
    {isAuthenticated ? <><span title={user?.sub}><ShieldCheck size={15}/> Conta conectada</span>
      <button type="button" onClick={logout}><LogOut size={15}/> Sair</button></> :
      <button type="button" disabled={!enabled || loading} onClick={() => login()}><LogIn size={15}/> {loading ? 'Verificando…' : 'Entrar / Criar conta'}</button>}
    {error && <small role="alert">{error}</small>}
  </div>;
}
