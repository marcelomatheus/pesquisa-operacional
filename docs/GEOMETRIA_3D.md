# Visualização tridimensional — PivôNauta

## Escopo

A análise 3D é habilitada somente para modelos com **exatamente 3 variáveis**, mantendo o gráfico 2D existente intacto e os modelos com mais de três variáveis sem uma projeção enganosa. A otimização matemática continua sendo executada pelo Simplex próprio; a malha 3D é uma visualização **independente**.

- Backend: `backend/src/pivonauta/geometry_3d.py` (Python puro, sem SciPy, NumPy, QHull).
- Endpoint público: `POST /api/v1/geometry/3d` com o mesmo corpo de modelo do endpoint 2D.
- Frontend: `OptimizationPlot3D.jsx`, importado sob demanda em `MathAnalysis.jsx`.
- Renderer: Three.js + React Three Fiber, cena WebGL com câmera orbitável, transparência, seleção de planos, vértices e ótimos.

## Implementação matemática

1. Relaxa integralidade somente para a geometria contínua e testa viabilidade pelo Simplex.
2. Calcula mínimos e máximos para cada uma das três coordenadas por seis chamadas ao mesmo Simplex, distinguindo eixos ilimitados.
3. Monta semiespaços normalizados das restrições, igualdades e limites explícitos das variáveis.
4. Determina uma janela finita de visualização baseada nos limites e em pontos viáveis/ótimos.
5. Encontra candidatos a vértices pela interseção de ternas de planos e filtra pela viabilidade, deduplicando geometricamente.
6. Agrupa pontos coplanares e constrói faces orientadas, trianguladas na camada de renderização.
7. Calcula dimensão afim: volume (3), plano/polígono (2), segmento (1) ou ponto (0).
8. Destaca o ótimo contínuo certificado separadamente. A camada inteira utiliza a solução do Branch and Bound existente, sem reinterpretar variáveis mistas.

**Regiões ilimitadas:** o sólido mostrado está recortado em uma janela de visualização e o retorno apresenta `bounded: false`, `clipped: true` e faces `viewport: true`. A superfície artificial **não** deve ser tratada como restrição real nem como certificação de conjunto limitado.

**Casos inconclusivos:** falhas de certificação, tempo de cálculo esgotado e número excessivo de interseções retornam `not_certified` sem fabricar visualização.

## API / contratos

Campos principais: `status`, `bounded`, `clipped`, `dimension`, `region_type`, `viewport`, `vertices`, `true_vertices`, `faces`, `edges`, `constraints`, `optimal_point`, `optimal_value`.

Cada face inclui `id`, `indices`, `normal` e `viewport`. Faces `viewport` são cortes de visualização. O índice `indices` referencia o vetor `vertices`, não `true_vertices`.

## Casos de teste

- Tetraedro e cubo limitados, com contagem conhecida de faces, vértices e arestas.
- Octante positivo e espaço livre, ambos ilimitados.
- Região vazia; igualdade degenerada em plano, segmento ou ponto.
- Isolamento dos endpoints 2D e 3D.
- Transformação de eixos, projeção uniformemente escalada e filtragem de índices de faces.

## Limites e decisões

- O problema original pode ter até 30 restrições; os limites de variáveis também geram planos e igualdades podem gerar dois semiespaços.
- A enumeração de combinações de planos é limitada (`MAX_INTERSECTIONS=140000`) e o orçamento de cálculo é finito.
- Para problemas geometricamente difíceis ou mal condicionados, é preferível retornar `not_certified` a exibir volume enganoso.
- A malha não enumera todos os pontos inteiros em 3D: o visualizador destaca o incumbente inteiro calculado pelo algoritmo próprio.
- WebGL indisponível: o componente apresenta uma mensagem clara e conserva os resultados tabulares quando a API tem geometria.
- Exportação 3D para PDF e planos animados de objetivo não estão neste PR.

## Verificação manual

1. Abra a aplicação e resolva um problema de 3 variáveis.
2. Vá a **Resultados → Plano gráfico**.
3. Arraste para girar, use o scroll para zoom e clique nas faces para inspecionar restrições.
4. Alterne as camadas, reveja os vértices e compare o ponto ótimo com o relatório numérico.
5. Repita com uma região ilimitada e confirme o aviso de recorte.
6. Repita com um modelo de 2 variáveis e confirme que o gráfico anterior não foi alterado.

Execute `npm test && npm run build` e `cd backend && pytest -q tests/test_geometry_3d.py` antes do merge, além da CI e smoke de produção.
