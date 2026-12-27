# Frontend Desktop — DFrezzingController (`frontend-vue`)

Interface gráfica desktop construída com **Vue 3 + TypeScript + Vite + Tailwind CSS v4** para controle unificado de aparelhos de ar-condicionado **Hisense** e **Midea / SmartHome**, integrada ao backend local (`api-python`) e empacotada via **Tauri v2**.

---

## Stack Tecnológica

* **Framework:** Vue 3 (`<script setup>`)
* **Linguagem:** TypeScript
* **Build / Dev Server:** Vite 8 + `vue-tsc`
* **Estilização:** CSS com tokens globais (`src/style.css`), `<style scoped>` e Tailwind CSS v4 (`@tailwindcss/vite`)
* **Estado / Utilitários:** Pinia e `lucide-vue-next`

---

## Funcionalidades e Telas do Aplicativo

### 1. Inicialização Automática de Sessão (`src/App.vue`)
* Ao abrir o aplicativo, consulta `GET /health` para verificar se já existe uma sessão restaurada no backend.
* Se houver sessão ativa, direciona diretamente para o painel de controle; caso contrário, exibe a tela de login.
* Persiste a preferência de unidade de temperatura (`°C` ou `°F`) no `localStorage` (`dfrezzing_temp_unit`).

### 2. Autenticação Multi-Marca (`src/views/LoginView.vue`)
* **Seletor de Fabricante (`BrandSelect.vue`):** Alterna entre **Hisense** (`ConnectLife`) e **Midea / SmartHome** (`MSmart / LAN`) com dicas contextuais para cada marca.
* **Campos e Usabilidade:** E-mail, senha com botão de exibir/ocultar e campo expansível opcional para informar o **IP local manualmente** no modo Midea.
* **Tratamento Amigável de Erros (`FriendlyAuthError` em `src/api/authService.ts`):** Traduz erros HTTP (`401`, `422`, `502`, `504`), códigos de nuvem (`3101`, `3102`), falhas de socket na porta `6444` e timeouts, realizando um probe em `/health` para diferenciar credenciais inválidas de um backend offline.

### 3. Painel Principal de Controle (`src/views/DashboardView.vue`)
* **Cabeçalho e Telemetria:**
  * Botão de atualização forçada (`GET /ac/status?force=true`).
  * Botão **Checar Status** para abrir a tela de diagnóstico.
  * Nome do aparelho, indicador de status online, marca conectada e leitura em tempo real do **sensor de temperatura ambiente** com cor térmica dinâmica.
  * Botão **Find Update** (`src/api/updateService.ts`) com aviso de versão instalada (`v0.1.0`).
  * Botão de desconexão com modal de confirmação (`Escape` ou clique externo fecha o modal) que executa `POST /auth/logout`.
* **Termostato Radial Interativo (`TemperatureControl.vue` e `TemperatureArcDial.vue`):**
  * Controle de temperatura alvo entre **16°C e 30°C** por arraste/clique no arco ou pelos botões internos `+` e `-`.
  * Paleta térmica dinâmica de 8 cores (`getThermalColor` em `src/types/ac.ts`, do azul glacial ao vermelho).
  * Seletor rápido **°C / °F** que atualiza a exibição local e envia `tempUnit` para o aparelho.
* **Modos Nativos e Capacidades Dinâmicas:**
  * Exibe somente os modos suportados pelo aparelho (`capabilities.modes`): **Refrigerar** (`cool`), **Aquecer** (`heat`), **Desumid.** (`dry`), **Ventilar** (`fan`) e **Auto** (`auto`), além do botão **Eco** quando `capabilities.eco` está habilitado.
  * Botão principal de energia (**Ligar** / **Desligar**).
  * Ações secundárias condicionais no dock inferior: **Oscilar** (`swing`) e **Dormir** (`sleep`).
  * Seletor segmentado de ventilação (**Auto**, **Baixa**, **Média**, **Alta**) filtrado por `capabilities.fanSpeeds`.
* **Sincronização Otimista, Fila e Polling:**
  * Atualiza o estado na interface imediatamente após cada clique, enfileira comandos sequencialmente (`flushCommandQueue`), aplica debounce de `300ms` para ajustes rápidos de temperatura/ventilação em aparelhos Hisense e protege os campos alterados por uma janela de propagação de `25s`.
  * Polling automático a cada `20s` somente enquanto a janela estiver visível e em foco.

### 4. Diagnóstico e Status (`src/views/StatusCheckView.vue`)
* Executa testes sequenciais de conectividade em **API Local (FastAPI `/health`)** e **Aparelho (`/ac/status`)**, exibindo o tempo de resposta em milissegundos (`ms`).
* Apresenta o resumo geral de integridade da conexão e a grade completa de telemetria atual: sensor ambiente, estado de energia, temperatura alvo, modo ativo, ventilação e recursos ativos (`Oscilar`, `Dormir`).

---

## Tokens de Tema (`src/style.css`)

| Token | Valor | Uso |
| :--- | :--- | :--- |
| `--bg` | `#0D0D0D` | Fundo principal e campos de entrada |
| `--surface` | `#161616` | Cartões, dock inferior e abas ativas |
| `--text` | `#FFFFFF` | Textos principais e leituras |
| `--muted` | `#A1A1AA` | Rótulos, subtítulos e controles inativos |
| `--accent-1` | `#00FF85` | Ação principal, estado ligado e confirmação positiva |
| `--accent-2` | `#1E90FF` | Ícone da marca, foco de inputs, seleção e links |
| `--border` | `rgba(255, 255, 255, 0.10)` | Bordas sutis de cartões e botões |

---

## Estrutura do Diretório

```text
frontend-vue/
├── public/                 # Ícones e arquivos estáticos
├── src/
│   ├── api/
│   │   ├── acService.ts    # Cliente de status e comandos (/ac/status, /ac/command)
│   │   ├── authService.ts  # Cliente de saúde/login/logout e mapeamento FriendlyAuthError
│   │   └── updateService.ts# Verificação de atualização do aplicativo
│   ├── assets/             # Recursos estáticos
│   ├── components/
│   │   ├── AcUnitVisual.vue        # Representação visual de unidade AC
│   │   ├── BrandSelect.vue         # Seletor de fabricante (Hisense / Midea)
│   │   ├── TemperatureArcDial.vue  # Arco SVG interativo de temperatura
│   │   └── TemperatureControl.vue  # Termostato radial completo com + / - e °C / °F
│   ├── types/
│   │   ├── ac.ts           # Tipos AcStatus, AcCommandPayload, paleta térmica e conversão °C/°F
│   │   └── auth.ts         # Tipos de marca, login, resposta de dispositivo e health
│   ├── views/
│   │   ├── LoginView.vue       # Tela de pareamento/autenticação
│   │   ├── DashboardView.vue   # Painel principal de controle do ar-condicionado
│   │   └── StatusCheckView.vue # Tela de diagnóstico de rede e telemetria
│   ├── App.vue             # Bootstrap de sessão e navegação entre views
│   ├── main.ts             # Ponto de entrada Vue
│   └── style.css           # Reset e tokens globais de tema escuro
├── changelog.md            # Histórico resumido de versões do frontend
├── index.html
├── package.json
├── README.md
└── vite.config.ts
```

---

## Pré-requisitos e Configuração

1. **Node.js 20+** e **npm** instalados.
2. Backend **FastAPI (`api-python`)** em execução na porta `8000` (`http://127.0.0.1:8000`).

### Variável de Ambiente (Opcional)
Para apontar para outra URL do backend, crie um arquivo `.env` na pasta `frontend-vue/`:

```env
VITE_API_URL=http://127.0.0.1:8000
```

---

## Comandos

Execute dentro de `frontend-vue/`:

```powershell
# Instalar dependências
npm install

# Iniciar servidor de desenvolvimento (http://localhost:5173)
npm run dev

# Verificar tipos TypeScript e gerar build de produção (dist/)
npm run build

# Visualizar build de produção localmente
npm run preview
```
