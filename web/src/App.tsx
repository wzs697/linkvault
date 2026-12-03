import { useEffect, useState, type FormEvent } from "react";
import "./styles.css";

type Bookmark = { id: number; title: string; url: string };

function BookmarkIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z" />
    </svg>
  );
}

export default function App() {
  const [token, setToken] = useState<string>(() => localStorage.getItem("token") ?? "");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [bookmarks, setBookmarks] = useState<Bookmark[]>([]);
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [toast, setToast] = useState("");
  const [busy, setBusy] = useState("");

  function showToast(message: string) {
    setToast(message);
    window.setTimeout(() => setToast(""), 2000);
  }

  async function request(path: string, options: RequestInit = {}) {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string>),
    };
    if (token) headers.Authorization = `Bearer ${token}`;

    const res = await fetch(`/api${path}`, { ...options, headers });
    if (res.status === 401) {
      localStorage.removeItem("token");
      setToken("");
      throw new Error("登录已失效，请重新登录");
    }
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "请求失败");
    }
    return res.json();
  }

  async function auth(mode: "login" | "register") {
    setError("");
    setBusy(mode);
    try {
      const data = await request(`/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      localStorage.setItem("token", data.token);
      setToken(data.token);
      showToast(mode === "login" ? "登录成功" : "注册成功");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  async function load() {
    try {
      setBookmarks(await request("/bookmarks"));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => {
    if (token) void load();
  }, [token]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy("submit");
    try {
      await request(editingId ? `/bookmarks/${editingId}` : "/bookmarks", {
        method: editingId ? "PUT" : "POST",
        body: JSON.stringify({ title, url }),
      });
      setTitle("");
      setUrl("");
      setEditingId(null);
      showToast(editingId ? "已保存" : "已添加");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  function startEdit(b: Bookmark) {
    setEditingId(b.id);
    setTitle(b.title);
    setUrl(b.url);
    setError("");
  }

  function cancelEdit() {
    setEditingId(null);
    setTitle("");
    setUrl("");
  }

  async function remove(id: number) {
    if (!window.confirm("确定删除这条书签吗？")) return;
    setError("");
    setBusy("delete");
    try {
      await request(`/bookmarks/${id}`, { method: "DELETE" });
      if (editingId === id) cancelEdit();
      showToast("已删除");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  function logout() {
    localStorage.removeItem("token");
    setToken("");
    setBookmarks([]);
    setEditingId(null);
  }

  if (!token) {
    return (
      <div className="card">
        <div className="brand">
          <div className="brand-logo"><BookmarkIcon /></div>
          <div>
            <h1>LinkVault</h1>
            <p className="tagline">你的链接，安全收好</p>
          </div>
        </div>
        <p className="sub">登录或注册，开始整理你的收藏。</p>
        <div className="field">
          <label htmlFor="username">用户名</label>
          <input
            id="username"
            placeholder="请输入用户名"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="password">密码</label>
          <input
            id="password"
            placeholder="请输入密码"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <div className="row">
          <button onClick={() => auth("login")} disabled={busy !== ""}>
            {busy === "login" ? "处理中..." : "登录"}
          </button>
          <button className="ghost" onClick={() => auth("register")} disabled={busy !== ""}>
            {busy === "register" ? "处理中..." : "注册"}
          </button>
        </div>
        {error && <p className="err">{error}</p>}
        {toast && <div className="toast">{toast}</div>}
      </div>
    );
  }

  return (
    <div className="card list-card">
      <div className="head">
        <div className="brand">
          <div className="brand-logo"><BookmarkIcon /></div>
          <div>
            <h1>LinkVault</h1>
            <p className="tagline">你的链接，安全收好</p>
          </div>
        </div>
        <button className="ghost" onClick={logout}>
          退出
        </button>
      </div>
      <form onSubmit={submit} className="form-row">
        <input
          placeholder="书签标题"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          required
        />
        <input
          placeholder="https://..."
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          required
        />
        <button type="submit" disabled={busy !== ""}>
          {busy === "submit" ? "处理中..." : editingId ? "保存" : "添加"}
        </button>
        {editingId && (
          <button type="button" className="ghost" onClick={cancelEdit} disabled={busy !== ""}>
            取消
          </button>
        )}
      </form>
      {error && <p className="err">{error}</p>}
      {toast && <div className="toast">{toast}</div>}
      <div className="divider" />
      <p className="list-label">我的书签 · {bookmarks.length}</p>
      <ul className="list">
        {bookmarks.map((b) => (
          <li key={b.id}>
            <div className="bookmark-main">
              <div className="favicon">{b.title.trim().charAt(0).toUpperCase() || "#"}</div>
              <div className="bookmark-text">
                <a href={b.url} target="_blank" rel="noreferrer">
                  {b.title}
                </a>
                <span>{b.url}</span>
              </div>
            </div>
            <div className="actions">
              <button className="ghost small" onClick={() => startEdit(b)} disabled={busy !== ""}>
                编辑
              </button>
              <button className="danger small" onClick={() => void remove(b.id)} disabled={busy !== ""}>
                {busy === "delete" ? "删除中..." : "删除"}
              </button>
            </div>
          </li>
        ))}
        {bookmarks.length === 0 && (
          <li className="empty">
            <div className="empty-icon"><BookmarkIcon /></div>
            <span>还没有书签，在上面添加第一条吧</span>
          </li>
        )}
      </ul>
    </div>
  );
}
