# Biblioteca por usuário — PostgreSQL existente

O Pivônauta **não cria um container PostgreSQL de produção**. A conexão é feita a uma instância PostgreSQL já executada na VPS.

## Preparar banco e rede

1. Criar um banco dedicado \`pivonauta\` e um usuário exclusivo com privilégios somente nesse banco.
2. Preferencialmente, conceder ao usuário da API privilégios DML e a um usuário distinto os privilégios necessários para migrações.
3. Configurar a rede Docker externa na variável \`DATABASE_NETWORK\`. O container PostgreSQL precisa estar acessível por hostname de serviço nessa rede; nunca publicar a porta 5432 na internet para esse projeto.
4. Configurar \`DATABASE_URL=postgresql+psycopg://usuario:senha@hostname:5432/pivonauta\` em arquivo privado, com caracteres especiais da senha codificados para URL.
5. Em ambientes de desenvolvimento/testes, pode-se usar PostgreSQL isolado ou SQLite para testes de unidade. A CI não necessita de credenciais da VPS.
6. Permitir saída HTTPS da API para os endpoints OIDC/JWKS e \`/userinfo\` do Auth0.

## Migrações

Antes de publicar nova versão, executar uma vez, com credenciais de migração e backup validado:

\`\`\`bash
docker compose --env-file .env.production -f compose.production.yaml run --rm --no-deps api alembic upgrade head
\`\`\`

**Atenção:** como a API tem filesystem read-only em produção, arquivos de migração são lidos do container. Não executar \`Base.metadata.create_all\` no startup. A readiness geral da API continua disponível, inclusive sem banco; requisições à biblioteca dependem da conexão PostgreSQL.

## Contas e compartilhamento

- O primeiro acesso autenticado faz \`POST /api/v1/account/bootstrap\`.
- O backend consulta \`/userinfo\` do Auth0 com o token do usuário. Somente e-mails verificados são indexados para compartilhamento.
- O dono concede \`view\` ou \`edit\` apenas a outro usuário que já tenha realizado o primeiro acesso.
- Modelos têm controle de revisão e \`If-Match\` para evitar sobrescritas silenciosas.
- Importação de modelos IndexedDB mantém os originais locais e possui idempotência via \`source_id\`.
- A API deve ser observada para erros de banco, conflitos de edição e tentativas de acesso negadas, sem registrar tokens nem o conteúdo completo dos modelos.

## Operação e segurança

Configurar backup consistente do banco lógico e testar restauração. Evitar \`docker compose down -v\` de infraestrutura compartilhada. Fazer rollback de aplicação por deploy da imagem anterior; migrações destrutivas exigem plano de rollback de dados próprio. Limites de pool: 3 conexões persistentes e 2 overflow por processo de API. Ajustar somente conforme conexões disponíveis na instância compartilhada.

A autenticação Auth0/OIDC é implementada no PR anterior, separado. Não realizar merge deste PR sem validar permissões com duas contas reais e a conectividade da VPS.
