# Auth0 OIDC — Pivônauta

Configure uma **Single Page Application** no Auth0 e uma API com JWT RS256.

- Allowed Callback URLs: `https://pivonauta.celodev.com.br/` e `http://localhost:5173/` para desenvolvimento.
- Allowed Logout URLs: as mesmas URLs.
- Allowed Web Origins e Allowed Origins (CORS): origens HTTPS exatas e origens locais necessárias.
- Defina `VITE_AUTH0_DOMAIN` (hostname sem protocolo), `VITE_AUTH0_CLIENT_ID` e `VITE_AUTH0_AUDIENCE` no build React.
- Defina `AUTH0_DOMAIN` e `AUTH0_AUDIENCE` no runtime FastAPI.
- A API valida assinatura RS256, JWKS, issuer, audience e vencimento.
- A aplicação usa Authorization Code + PKCE, estado, nonce e validação de ID Token com WebCrypto.
- O Access Token é mantido no sessionStorage da aba; não há Refresh Token. Sessões expiradas solicitam novo login.
- O frontend nunca determina autorização de dados: isso é responsabilidade da API.
- Não incluir Client Secret no frontend nem registrar tokens em logs.
- `/api/v1/auth/me` é protegido, enquanto os endpoints de otimização permanecem públicos.
- A API precisa de saída HTTPS para o JWKS do Auth0, sem expor portas no host.

A persistência por usuário é entregue em PR separado.
