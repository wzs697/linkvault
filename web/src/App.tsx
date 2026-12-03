import { useEffect, useState, type FormEvent } from "react";
import "./styles.css";

type Bookmark = { id: number; title: string; url: string };

export default function App() {
  const [token, setToken] = useState<string>(() => localStorage.getItem("token") ?? "");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [bookmarks, setBookmarks] = useState<Bookmark[]>([]);
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);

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
    try {
      const data = await request(`/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      localStorage.setItem("token", data.token);
      setToken(data.token);
    } catch (e) {
      setError((e as Error).message);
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
    try {
      await request(editingId ? `/bookmarks/${editingId}` : "/bookmarks", {
        method: editingId ? "PUT" : "POST",
        body: JSON.stringify({ title, url }),
      });
      setTitle("");
      setUrl("");
      setEditingId(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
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
    setError("");
    try {
      await request(`/bookmarks/${id}`, { method: "DELETE" });
      if (editingId === id) cancelEdit();
      await load();
    } catch (e) {
      setError((e as Error).message);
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
        <h1>LinkVault</h1>
        <p className="sub">登录或注册后管理你的书签</p>
        <input
          placeholder="用户名"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
        <input
          placeholder="密码"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <div className="row">
          <button onClick={() => auth("login")}>登录</button>
          <button className="ghost" onClick={() => auth("register")}>
            注册
          </button>
        </div>
        {error && <p className="err">{error}</p>}
      </div>
    );
  }

  return (
    <div className="card">
      <div className="head">
        <h1>LinkVault</h1>
        <button className="ghost" onClick={logout}>
          退出
        </button>
      </div>
      <form onSubmit={submit} className="row">
        <input
          placeholder="标题"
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
        <button type="submit">{editingId ? "保存" : "添加"}</button>
        {editingId && (
          <button type="button" className="ghost" onClick={cancelEdit}>
            取消
          </button>
        )}
      </form>
      {error && <p className="err">{error}</p>}
      <ul className="list">
        {bookmarks.map((b) => (
          <li key={b.id}>
            <div className="bookmark-main">
              <a href={b.url} target="_blank" rel="noreferrer">
                {b.title}
              </a>
              <span>{b.url}</span>
            </div>
            <div className="actions">
              <button className="ghost small" onClick={() => startEdit(b)}>
                编辑
              </button>
              <button className="ghost small" onClick={() => void remove(b.id)}>
                删除
              </button>
            </div>
          </li>
        ))}
        {bookmarks.length === 0 && <li className="empty">还没有书签，先添加一条吧</li>}
      </ul>
    </div>
  );
}
