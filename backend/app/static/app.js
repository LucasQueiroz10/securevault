"use strict";

// Todo conteúdo vindo da API entra na página por textContent, nunca por
// innerHTML: um título com <script> aparece como texto e não é executado.

const $ = (id) => document.getElementById(id);
const TOKEN_KEY = "securevault.token";
const CLIPBOARD_CLEAR_MS = 30000;

const state = {
  categories: [],
  credentials: [],
  selectedCategory: null, // null = todas
  current: null, // credencial aberta (com os dados decifrados)
  editing: null, // "new" | id em edição | null
};

// --- API ---------------------------------------------------------------------

class SessionExpired extends Error {}

function token() {
  return sessionStorage.getItem(TOKEN_KEY);
}

async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token()) headers.Authorization = `Bearer ${token()}`;

  const response = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (response.status === 401 && token()) {
    throw new SessionExpired();
  }
  return response;
}

async function apiJson(path, options) {
  const response = await api(path, options);
  if (!response.ok) {
    const error = new Error(`status ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

// Erros inesperados em qualquer ação do cofre passam por aqui.
async function guarded(action) {
  try {
    await action();
  } catch (error) {
    if (error instanceof SessionExpired) {
      endSession("Sua sessão terminou. Entre de novo para abrir o cofre.");
    } else {
      showVaultMessage("error", "A API não respondeu como esperado. Tente de novo em alguns instantes.");
    }
  }
}

// --- Status da API -------------------------------------------------------------

async function refreshApiStatus() {
  const status = $("api-status");
  try {
    const response = await fetch("/health");
    if (!response.ok) throw new Error();
    const { version } = await response.json();
    status.dataset.state = "online";
    status.textContent = `API no ar · versão ${version}`;
  } catch {
    status.dataset.state = "offline";
    status.textContent = "API indisponível";
  }
}

// --- Entrar e criar conta ---------------------------------------------------

function showAuthMessage(kind, text) {
  const box = $("auth-message");
  box.dataset.kind = kind;
  box.textContent = text;
  box.hidden = false;
  box.focus();
}

function selectAuthTab(name) {
  const login = name === "login";
  $("tab-login").setAttribute("aria-selected", String(login));
  $("tab-register").setAttribute("aria-selected", String(!login));
  $("login-form").hidden = !login;
  $("register-form").hidden = login;
  $("auth-message").hidden = true;
  (login ? $("login-username") : $("username")).focus();
}

function setFieldError(name, text) {
  const input = $(name);
  const error = $(`${name}-error`);
  error.textContent = text;
  error.hidden = !text;
  if (text) input.setAttribute("aria-invalid", "true");
  else input.removeAttribute("aria-invalid");
}

function validateRegistration(username, password, confirmation) {
  const errors = {};
  if (username.length < 3 || username.length > 50) errors.username = "Use um nome de usuário de 3 a 50 caracteres.";
  if (password.length < 8) errors.password = "Use uma senha com pelo menos 8 caracteres.";
  if (password !== confirmation) errors.confirmation = "As senhas não são iguais. Digite a mesma senha nos dois campos.";
  return errors;
}

async function login(username, password) {
  const response = await fetch("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (response.status === 200) {
    const data = await response.json();
    sessionStorage.setItem(TOKEN_KEY, data.access_token);
    await startSession(data.username);
    return true;
  }
  if (response.status === 401) {
    showAuthMessage("error", "Usuário ou senha incorretos.");
  } else if (response.status === 429) {
    const minutes = Math.ceil(Number(response.headers.get("Retry-After") || 60) / 60);
    showAuthMessage("error", `Muitas tentativas erradas. Tente de novo em ${minutes} min.`);
  } else {
    showAuthMessage("error", "Não foi possível entrar agora. Tente de novo em alguns instantes.");
  }
  return false;
}

async function withBusyButton(button, busyText, action) {
  const original = button.textContent;
  button.disabled = true;
  button.textContent = busyText;
  try {
    await action();
  } catch {
    showAuthMessage("error", "Não foi possível falar com a API. Verifique se ela está no ar e tente de novo.");
  } finally {
    button.disabled = false;
    button.textContent = original;
    refreshApiStatus();
  }
}

$("tab-login").addEventListener("click", () => selectAuthTab("login"));
$("tab-register").addEventListener("click", () => selectAuthTab("register"));

$("login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const username = $("login-username").value.trim();
  const password = $("login-password").value;
  if (!username || !password) {
    showAuthMessage("error", "Informe o nome de usuário e a senha.");
    return;
  }
  withBusyButton($("login-submit"), "Entrando…", async () => {
    if (await login(username, password)) $("login-form").reset();
  });
});

$("register-form").addEventListener("submit", (event) => {
  event.preventDefault();
  $("auth-message").hidden = true;
  ["username", "password", "confirmation"].forEach((name) => setFieldError(name, ""));

  const username = $("username").value.trim();
  const password = $("password").value;
  const errors = validateRegistration(username, password, $("confirmation").value);
  const invalid = Object.keys(errors);
  if (invalid.length > 0) {
    invalid.forEach((name) => setFieldError(name, errors[name]));
    $(invalid[0]).focus();
    return;
  }

  withBusyButton($("submit"), "Criando conta…", async () => {
    const response = await fetch("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (response.status === 201) {
      $("register-form").reset();
      await login(username, password);
    } else if (response.status === 409) {
      setFieldError("username", "Esse nome de usuário já está em uso. Escolha outro.");
      $("username").focus();
    } else if (response.status === 422) {
      showAuthMessage("error", "A API recusou os dados informados. Confira os campos e tente de novo.");
    } else {
      showAuthMessage("error", "A API não conseguiu criar a conta. Tente de novo em alguns instantes.");
    }
  });
});

// --- Sessão -------------------------------------------------------------------

async function startSession(username) {
  $("auth-view").hidden = true;
  $("vault-view").hidden = false;
  $("current-user").textContent = username;
  $("current-user").hidden = false;
  $("logout").hidden = false;
  showPane("empty");
  await guarded(async () => {
    await loadCategories();
    await loadCredentials();
  });
}

// Apaga da página tudo o que veio do cofre.
function endSession(message) {
  sessionStorage.removeItem(TOKEN_KEY);
  state.categories = [];
  state.credentials = [];
  state.current = null;
  state.editing = null;
  state.selectedCategory = null;
  $("category-list").replaceChildren();
  $("credential-list").replaceChildren();
  $("audit-list").replaceChildren();
  $("credential-form").reset();
  $("search").value = "";
  $("vault-view").hidden = true;
  $("auth-view").hidden = false;
  $("current-user").hidden = true;
  $("logout").hidden = true;
  selectAuthTab("login");
  if (message) showAuthMessage("error", message);
}

$("logout").addEventListener("click", async () => {
  try {
    await api("/auth/logout", { method: "POST" });
  } catch {
    // A sessão é apagada na página de qualquer forma.
  }
  endSession();
});

// --- Categorias -------------------------------------------------------------

function categoryName(id) {
  const category = state.categories.find((c) => c.id === id);
  return category ? category.name : "Sem categoria";
}

async function loadCategories() {
  state.categories = await apiJson("/categories");
  renderCategories();
  renderCategoryOptions();
}

function renderCategories() {
  const list = $("category-list");
  const items = [{ id: null, name: "Todas" }, ...state.categories];
  list.replaceChildren(
    ...items.map((category) => {
      const li = document.createElement("li");
      li.className = "category-item";

      const select = document.createElement("button");
      select.type = "button";
      select.className = "category-select";
      select.textContent = category.name;
      select.setAttribute("aria-pressed", String(state.selectedCategory === category.id));
      select.addEventListener("click", () => {
        state.selectedCategory = category.id;
        renderCategories();
        guarded(loadCredentials);
      });
      li.append(select);

      if (category.id) {
        const rename = document.createElement("button");
        rename.type = "button";
        rename.className = "button-icon";
        rename.textContent = "Renomear";
        rename.setAttribute("aria-label", `Renomear ${category.name}`);
        rename.addEventListener("click", () => guarded(() => renameCategory(category)));

        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "button-icon";
        remove.textContent = "Excluir";
        remove.setAttribute("aria-label", `Excluir ${category.name}`);
        remove.addEventListener("click", () => guarded(() => deleteCategory(category)));
        li.append(rename, remove);
      }
      return li;
    }),
  );
}

function renderCategoryOptions() {
  const select = $("cred-category");
  const none = new Option("Sem categoria", "");
  select.replaceChildren(none, ...state.categories.map((c) => new Option(c.name, c.id)));
}

function showCategoryError(text) {
  $("category-error").textContent = text;
  $("category-error").hidden = !text;
}

$("category-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const name = $("category-name").value.trim();
  if (!name) return;
  guarded(async () => {
    const response = await api("/categories", { method: "POST", body: { name } });
    if (response.status === 409) {
      showCategoryError("Já existe uma categoria com esse nome.");
      return;
    }
    if (!response.ok) throw new Error();
    showCategoryError("");
    $("category-name").value = "";
    await loadCategories();
  });
});

async function renameCategory(category) {
  const name = (prompt("Novo nome da categoria:", category.name) || "").trim();
  if (!name || name === category.name) return;
  const response = await api(`/categories/${category.id}`, { method: "PUT", body: { name } });
  if (response.status === 409) {
    showCategoryError("Já existe uma categoria com esse nome.");
    return;
  }
  if (!response.ok) throw new Error();
  showCategoryError("");
  await loadCategories();
  await loadCredentials();
}

async function deleteCategory(category) {
  if (!confirm(`Excluir a categoria "${category.name}"? As credenciais dela ficam sem categoria.`)) return;
  await apiJson(`/categories/${category.id}`, { method: "DELETE" });
  if (state.selectedCategory === category.id) state.selectedCategory = null;
  await loadCategories();
  await loadCredentials();
  if (state.current && state.current.category_id === category.id) await openCredential(state.current.id, false);
}

// --- Credenciais ------------------------------------------------------------

let searchTimer;
$("search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => guarded(loadCredentials), 250);
});

async function loadCredentials() {
  const params = new URLSearchParams();
  if (state.selectedCategory) params.set("category_id", state.selectedCategory);
  const search = $("search").value.trim();
  if (search) params.set("q", search);
  state.credentials = await apiJson(`/credentials?${params}`);
  renderCredentials(search);
}

function renderCredentials(search) {
  const count = state.credentials.length;
  const where = state.selectedCategory ? ` em ${categoryName(state.selectedCategory)}` : "";
  const plural = count === 1 ? "credencial" : "credenciais";
  $("list-caption").textContent = search
    ? `${count} ${plural}${where} com "${search}"`
    : `${count} ${plural}${where}`;

  $("credential-list").replaceChildren(
    ...state.credentials.map((credential) => {
      const li = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "credential-item";
      button.setAttribute("aria-current", String(state.current?.id === credential.id));

      const title = document.createElement("span");
      title.className = "credential-title";
      title.textContent = credential.title;
      const category = document.createElement("span");
      category.className = "hint";
      category.textContent = categoryName(credential.category_id);

      button.append(title, category);
      button.addEventListener("click", () => guarded(() => openCredential(credential.id)));
      li.append(button);
      return li;
    }),
  );
}

function showPane(name) {
  $("detail-empty").hidden = name !== "empty";
  $("detail-view").hidden = name !== "view";
  $("credential-form").hidden = name !== "form";
  $("audit-view").hidden = name !== "audit";
  $("vault-message").hidden = true;
}

function showVaultMessage(kind, text) {
  const box = $("vault-message");
  box.dataset.kind = kind;
  box.textContent = text;
  box.hidden = false;
  box.focus();
}

function formatDate(value) {
  return value ? new Date(value).toLocaleString("pt-BR") : "";
}

function hidePassword() {
  $("view-password").textContent = "••••••••••";
  $("view-password").classList.add("secret");
  $("toggle-password").textContent = "Mostrar";
  $("toggle-password").setAttribute("aria-pressed", "false");
}

async function openCredential(id, focus = true) {
  const credential = await apiJson(`/credentials/${id}`);
  state.current = credential;
  state.editing = null;

  $("view-title").textContent = credential.title;
  $("view-category").textContent = categoryName(credential.category_id);
  $("view-username").textContent = credential.username || "—";
  hidePassword();

  const url = $("view-url");
  url.replaceChildren();
  if (/^https?:\/\//i.test(credential.url)) {
    const link = document.createElement("a");
    link.href = credential.url;
    link.textContent = credential.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    url.append(link);
  } else {
    url.textContent = credential.url || "—";
  }
  $("view-notes").textContent = credential.notes || "—";

  const updated = credential.updated_at ? ` · Alterada em ${formatDate(credential.updated_at)}` : "";
  $("view-dates").textContent = `Criada em ${formatDate(credential.created_at)}${updated}`;

  showPane("view");
  renderCredentials($("search").value.trim());
  if (focus) $("view-title").focus?.();
}

$("toggle-password").addEventListener("click", () => {
  const shown = $("toggle-password").getAttribute("aria-pressed") === "true";
  if (shown || !state.current) {
    hidePassword();
    return;
  }
  $("view-password").textContent = state.current.password;
  $("view-password").classList.remove("secret");
  $("toggle-password").textContent = "Ocultar";
  $("toggle-password").setAttribute("aria-pressed", "true");
});

let clipboardTimer;
document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", () =>
    guarded(async () => {
      if (!state.current) return;
      const field = button.dataset.copy;
      const value = state.current[field];
      if (!value) return;
      try {
        await navigator.clipboard.writeText(value);
      } catch {
        showVaultMessage("error", "O navegador não permitiu copiar. Use Mostrar e copie manualmente.");
        return;
      }
      if (field === "password") {
        await api(`/credentials/${state.current.id}/copied`, { method: "POST" });
        // Tenta limpar a área de transferência depois de um tempo.
        clearTimeout(clipboardTimer);
        clipboardTimer = setTimeout(() => navigator.clipboard.writeText("").catch(() => {}), CLIPBOARD_CLEAR_MS);
      }
      const original = button.textContent;
      button.textContent = "Copiado";
      setTimeout(() => (button.textContent = original), 1500);
    }),
  );
});

// --- Formulário de credencial -----------------------------------------------

function openForm(credential) {
  state.editing = credential ? credential.id : "new";
  $("form-title").textContent = credential ? "Editar credencial" : "Nova credencial";
  $("cred-title").value = credential?.title ?? "";
  $("cred-category").value = credential?.category_id ?? state.selectedCategory ?? "";
  $("cred-username").value = credential?.username ?? "";
  $("cred-password").value = credential?.password ?? "";
  $("cred-password").type = "password";
  $("cred-password-toggle").textContent = "Mostrar";
  $("cred-password-toggle").setAttribute("aria-pressed", "false");
  $("cred-url").value = credential?.url ?? "";
  $("cred-notes").value = credential?.notes ?? "";
  $("credential-error").hidden = true;
  showPane("form");
  $("cred-title").focus();
}

$("new-credential").addEventListener("click", () => openForm(null));
$("edit-credential").addEventListener("click", () => openForm(state.current));
$("cancel-credential").addEventListener("click", () => {
  if (state.editing !== "new" && state.current) {
    state.editing = null;
    showPane("view");
  } else {
    showPane("empty");
  }
});

$("cred-password-toggle").addEventListener("click", () => {
  const input = $("cred-password");
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  $("cred-password-toggle").textContent = show ? "Ocultar" : "Mostrar";
  $("cred-password-toggle").setAttribute("aria-pressed", String(show));
});

// Senha aleatória com o gerador criptográfico do navegador. A rejeição dos
// valores altos evita que alguns caracteres saiam mais que outros.
function generatePassword(length = 20) {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%&*-_=+?";
  const limit = 256 - (256 % alphabet.length);
  const result = [];
  while (result.length < length) {
    for (const byte of crypto.getRandomValues(new Uint8Array(length * 2))) {
      if (byte < limit && result.length < length) result.push(alphabet[byte % alphabet.length]);
    }
  }
  return result.join("");
}

$("generate-password").addEventListener("click", () => {
  $("cred-password").value = generatePassword();
  $("cred-password").type = "text";
  $("cred-password-toggle").textContent = "Ocultar";
  $("cred-password-toggle").setAttribute("aria-pressed", "true");
});

function showCredentialError(text) {
  $("credential-error").textContent = text;
  $("credential-error").hidden = !text;
}

$("credential-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const payload = {
    title: $("cred-title").value.trim(),
    category_id: $("cred-category").value || null,
    username: $("cred-username").value,
    password: $("cred-password").value,
    url: $("cred-url").value.trim(),
    notes: $("cred-notes").value,
  };
  if (!payload.title) {
    showCredentialError("Informe um título.");
    $("cred-title").focus();
    return;
  }
  if (!payload.password) {
    showCredentialError("Informe a senha ou use Gerar.");
    $("cred-password").focus();
    return;
  }

  const button = $("save-credential");
  button.disabled = true;
  guarded(async () => {
    const isNew = state.editing === "new";
    const response = await api(isNew ? "/credentials" : `/credentials/${state.editing}`, {
      method: isNew ? "POST" : "PUT",
      body: payload,
    });
    if (response.status === 422) {
      showCredentialError("A API recusou os dados. Confira o tamanho dos campos e a categoria.");
      return;
    }
    if (!response.ok) throw new Error();
    const saved = await response.json();
    await loadCredentials();
    await openCredential(saved.id);
    showVaultMessage("success", isNew ? "Credencial criada." : "Alterações salvas.");
  }).finally(() => {
    button.disabled = false;
  });
});

$("delete-credential").addEventListener("click", () =>
  guarded(async () => {
    if (!state.current) return;
    if (!confirm(`Excluir "${state.current.title}"? Essa ação não pode ser desfeita.`)) return;
    await apiJson(`/credentials/${state.current.id}`, { method: "DELETE" });
    state.current = null;
    await loadCredentials();
    showPane("empty");
    showVaultMessage("success", "Credencial excluída.");
  }),
);

// --- Histórico ----------------------------------------------------------------

const AUDIT_LABELS = {
  created: "Criou",
  viewed: "Abriu",
  updated: "Alterou",
  deleted: "Excluiu",
  password_copied: "Copiou a senha de",
  login: "Entrou na conta",
  login_failed: "Tentativa de login com senha errada",
};

$("show-audit").addEventListener("click", () =>
  guarded(async () => {
    const entries = await apiJson("/audit?limit=100");
    $("audit-list").replaceChildren(
      ...entries.map((entry) => {
        const li = document.createElement("li");
        const what = document.createElement("span");
        const label = AUDIT_LABELS[entry.action] || entry.action;
        what.textContent = entry.credential_title ? `${label} "${entry.credential_title}"` : label;
        if (entry.action === "login_failed") what.className = "error";
        const when = document.createElement("time");
        when.className = "hint";
        when.dateTime = entry.timestamp;
        when.textContent = formatDate(entry.timestamp);
        li.append(what, when);
        return li;
      }),
    );
    state.current = null;
    showPane("audit");
    renderCredentials($("search").value.trim());
  }),
);

// --- Início -------------------------------------------------------------------

async function init() {
  refreshApiStatus();
  if (!token()) {
    selectAuthTab("login");
    return;
  }
  try {
    const me = await apiJson("/auth/me");
    await startSession(me.username);
  } catch {
    endSession();
  }
}

init();
