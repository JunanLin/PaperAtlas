import { useEffect, useRef, useState } from "react";
import { X, Server, FolderOpen, Radio, LoaderCircle, Check } from "lucide-react";
import { get } from "./library";
import "./preferences.css";

type Connection = {
  route: "" | "ssh" | "tailscale";
  endpoint: string;
  station: string;
  ssh_user: string;
  ssh_port: number;
  strata_port: number;
  station_bind: boolean;
  review_timeout: number;
};
type Form = {
  connection: Connection;
  model: string;
  root: string;
  style: string;
  master: string;
  Core: string;
  Adjacent: string;
  Explore: string;
  daily: boolean;
  lookup: boolean;
};
type KeyStatus = { stored: boolean; has_key: boolean };
type Options = KeyStatus & {
  browse: boolean;
  form: Form;
  styles: string[];
  miner: string;
  ready: boolean;
};
const url = "/api/preferences";
const tabs = [
  { name: "Model", icon: Server },
  { name: "Library & slides", icon: FolderOpen },
  { name: "Discovery", icon: Radio },
];
export async function post<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url + path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-PaperAtlas-Preferences": "confirmed",
    },
    body: JSON.stringify(body),
    signal,
  });
  const result = await response.json();
  if (!response.ok)
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Check the connection fields, ports and timeout.",
    );
  return result;
}

export default function Preferences({
  close,
  discovery,
  refresh,
}: {
  close: () => void;
  discovery: boolean;
  refresh: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [options, setOptions] = useState<Options>();
  const [form, setForm] = useState<Form>();
  const [tab, setTab] = useState(discovery ? 2 : 0);
  const [token, setToken] = useState("");
  const [key, setKey] = useState<KeyStatus>({ has_key: false, stored: false });
  const [remember, setRemember] = useState(false);
  const [remove, setRemove] = useState(false);
  const [auto, setAuto] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [models, setModels] = useState<string[]>([]);
  const [verified, setVerified] = useState(false);
  const [result, setResult] = useState("");
  const connectionTimer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(connectionTimer.current), []);
  useEffect(() => {
    dialog.current!.showModal();
    const c = new AbortController();
    get<Options>(url, c.signal)
      .then((o) => {
        setOptions(o);
        setForm(o.form);
        setKey(o);
        setRemember(o.stored);
      })
      .catch(() => {
        if (!c.signal.aborted) setError("Could not load preferences.");
      });
    return () => c.abort();
  }, []);
  const conn = form?.connection;
  useEffect(() => {
    if (!conn || conn === options?.form.connection || token) return;
    const c = new AbortController();
    const timer = setTimeout(
      () =>
        post<KeyStatus>("/key", conn, c.signal)
          .then((k) => {
            setKey(k);
            setRemember(k.stored);
          })
          .catch(() => {}),
      250,
    );
    return () => {
      clearTimeout(timer);
      c.abort();
    };
  }, [conn, options, token]);
  function update(fields: Partial<Form>) {
    if (form) setForm({ ...form, ...fields });
  }
  function changeConnection(fields: Partial<Connection>) {
    if (!conn) return;
    const next = { ...conn, ...fields };
    if (fields.route === "")
      next.endpoint = options?.form.connection.route
        ? "http://127.0.0.1:11434/v1"
        : options!.form.connection.endpoint;
    update({ connection: next, model: "" });
    setToken("");
    setKey({ has_key: false, stored: false });
    setRemember(false);
    setRemove(false);
    setAuto(false);
    setModels([]);
    setVerified(false);
    setError("");
    setResult("");
  }
  async function browse(kind: "root" | "master") {
    setBusy("Choose a path in the system dialog…");
    setError("");
    try {
      const { path } = await post<{ path: string }>("/browse/" + kind, {});
      if (path) update({ [kind]: path });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Enter a path instead.");
    } finally {
      setBusy("");
    }
  }
  async function submit(action: "probe" | "save" | "sync") {
    if (!form || !conn || !options || busy) return;
    window.clearTimeout(connectionTimer.current);
    setError("");
    setResult("");
    const key_action = remove
      ? "remove"
      : remember
        ? "save"
        : token || key.stored
          ? "session"
          : "keep";
    const payload = {
      ...form,
      token,
      key_action,
      auto: auto && action === "sync",
    };
    setBusy(
      action === "probe"
        ? "Requesting model IDs…"
        : action === "sync"
          ? "Syncing library…"
          : "Saving…",
    );
    try {
      if (action === "probe") {
        const response = await post<{ models: string[] }>("/models", payload);
        setModels(response.models);
        setVerified(true);
        if (!form.model) update({ model: response.models[0] });
        const count = response.models.length;
        setResult(
          `Connected · ${count} model ID${count === 1 ? "" : "s"} received. No papers sent.`,
        );
        connectionTimer.current = window.setTimeout(() => setResult(""), 3000);
      } else {
        const response = await post<{ message: string }>("?sync=" + (action === "sync"), payload);
        refresh();
        if (action === "sync") {
          setOptions({ ...options, form });
          setAuto(false);
          setResult(response.message);
          setToken("");
          setRemove(false);
          setKey({
            stored: key_action === "save",
            has_key: !remove && !!(token || key.has_key),
          });
        } else close();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not reach Noetic.");
    } finally {
      setBusy("");
    }
  }
  const needsTest =
    conn?.route &&
    !verified &&
    (!!token ||
      Object.keys(conn).some(
        (k) =>
          k !== "review_timeout" &&
          conn[k as keyof Connection] !== options?.form.connection[k as keyof Connection],
      ));
  return (
    <dialog
      className="preferences"
      ref={dialog}
      aria-label="Preferences"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <div className="prefHead">
        <h2>Preferences</h2>
        <button aria-label="Close preferences" disabled={!!busy} className="icon" onClick={close}>
          <X />
        </button>
      </div>
      <nav aria-label="Preference sections">
        {tabs.map(({ name, icon: Icon }, i) => (
          <button key={name} aria-pressed={tab === i} onClick={() => setTab(i)}>
            <Icon />
            {name}
          </button>
        ))}
      </nav>
      <fieldset disabled={!!busy}>
        {!form && !error && "Loading preferences…"}
        {form && conn && options && (
          <>
            {tab === 0 && (
              <>
                <label>
                  Connection
                  <select
                    value={conn.route}
                    onChange={(e) =>
                      changeConnection({
                        route: e.target.value as Connection["route"],
                      })
                    }
                  >
                    <option value="">OpenAI-compatible API</option>
                    <option value="ssh">Managed SSH</option>
                    <option value="tailscale">Direct Tailscale</option>
                  </select>
                </label>
                {conn.route ? (
                  <>
                    <p>
                      {conn.route === "ssh"
                        ? "Use a trusted SSH host with a working key or agent. The API key below is for the model server."
                        : "Use a trusted Tailscale peer. HTTP relies on your encrypted tailnet connection."}
                    </p>
                    <div className="prefPair">
                      <label>
                        Host {conn.route === "tailscale" ? "IP" : "name or IP"}
                        <input
                          value={conn.station}
                          onChange={(e) => changeConnection({ station: e.target.value })}
                        />
                      </label>
                      <label>
                        API port
                        <input
                          type="number"
                          min={1}
                          max={65535}
                          value={conn.strata_port || ""}
                          onChange={(e) =>
                            changeConnection({
                              strata_port: Number(e.target.value),
                            })
                          }
                        />
                      </label>
                    </div>
                    {conn.route === "ssh" && (
                      <>
                        <div className="prefPair">
                          <label>
                            SSH username
                            <input
                              value={conn.ssh_user}
                              onChange={(e) => changeConnection({ ssh_user: e.target.value })}
                            />
                          </label>
                          <label>
                            SSH port
                            <input
                              type="number"
                              min={1}
                              max={65535}
                              value={conn.ssh_port || ""}
                              onChange={(e) =>
                                changeConnection({
                                  ssh_port: Number(e.target.value),
                                })
                              }
                            />
                          </label>
                        </div>
                        <label>
                          <input
                            type="checkbox"
                            checked={conn.station_bind}
                            onChange={(e) =>
                              changeConnection({
                                station_bind: e.target.checked,
                              })
                            }
                          />
                          Forward to the host IP instead of remote localhost
                        </label>
                      </>
                    )}
                    <label>
                      Review timeout (minutes)
                      <input
                        type="number"
                        min={1}
                        max={60}
                        value={conn.review_timeout / 60 || ""}
                        onChange={(e) =>
                          update({
                            connection: {
                              ...conn,
                              review_timeout: Number(e.target.value) * 60,
                            },
                          })
                        }
                      />
                    </label>
                  </>
                ) : (
                  <label>
                    Base URL
                    <input
                      type="url"
                      value={conn.endpoint}
                      placeholder="https://host.example/v1"
                      onChange={(e) => changeConnection({ endpoint: e.target.value })}
                    />
                    <small>Include the API version. Use HTTPS or a local HTTP server.</small>
                  </label>
                )}
                <label>
                  API key
                  <input
                    type="password"
                    autoComplete="new-password"
                    value={token}
                    disabled={remove}
                    placeholder={
                      remove
                        ? "Key will be cleared"
                        : key.has_key
                          ? key.stored
                            ? "Saved key · type to replace"
                            : "Session key · type to replace"
                          : "Optional"
                    }
                    onChange={(e) => {
                      setToken(e.target.value);
                      setVerified(false);
                      setModels([]);
                      setResult("");
                    }}
                  />
                </label>
                <label>
                  <input
                    type="checkbox"
                    disabled={remove}
                    checked={remember && !remove}
                    onChange={(e) => setRemember(e.target.checked)}
                  />
                  Save key on this computer, unencrypted
                </label>
                {key.has_key && (
                  <label>
                    <input
                      type="checkbox"
                      checked={remove}
                      onChange={(e) => {
                        setRemove(e.target.checked);
                        setVerified(false);
                        setToken("");
                        setModels([]);
                        setResult("");
                      }}
                    />
                    Remove the key for this connection on save
                  </label>
                )}
                {key.stored && !remember && !remove && (
                  <small>
                    Saving removes the disk copy and keeps the key until this server stops.
                  </small>
                )}
                <div className="modelRow">
                  <label>
                    Model ID
                    <input
                      list="modelIds"
                      value={form.model}
                      placeholder="Type or fetch a model ID"
                      onChange={(e) => {
                        update({ model: e.target.value });
                        setAuto(false);
                      }}
                    />
                  </label>
                  <button onClick={() => submit("probe")}>Test &amp; fetch models</button>
                </div>
                <datalist id="modelIds">
                  {models.map((m) => (
                    <option key={m} value={m} />
                  ))}
                </datalist>
                {models.length > 0 && (
                  <label>
                    Available models
                    <select
                      value={form.model}
                      onChange={(e) => {
                        update({ model: e.target.value });
                        setAuto(false);
                      }}
                    >
                      <option value="">Select a model</option>
                      {models.map((m) => (
                        <option key={m}>{m}</option>
                      ))}
                    </select>
                  </label>
                )}
                {needsTest && <small>Test this remote connection before saving.</small>}
              </>
            )}
            {tab === 1 && (
              <>
                <div className="modelRow">
                  <label>
                    Zotero data or PDF folder
                    <input
                      value={form.root}
                      onChange={(e) => update({ root: e.target.value })}
                      placeholder="Absolute path or ~/Documents/Papers"
                    />
                  </label>
                  {options.browse && <button onClick={() => browse("root")}>Browse</button>}
                </div>
                <small>
                  Save &amp; sync indexes this folder and replaces the active paper list. Zotero
                  stays unchanged.
                </small>
                <label>
                  Slide design
                  <select value={form.style} onChange={(e) => update({ style: e.target.value })}>
                    {options.styles.map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </label>
                <div className="modelRow">
                  <label>
                    Custom PowerPoint master
                    <input
                      placeholder="Optional .pptx file path"
                      value={form.master}
                      onChange={(e) => update({ master: e.target.value })}
                    />
                  </label>
                  {options.browse && <button onClick={() => browse("master")}>Browse</button>}
                </div>
                <small>Use an empty 16:9 deck with a blank layout. Applies to new exports.</small>
                <p>
                  MinerU {options.miner} · {options.ready ? "Ready" : "Prepared on first use"}.
                  Local PDF extraction may download model weights.
                </p>
                <label>
                  <input
                    type="checkbox"
                    checked={form.lookup}
                    onChange={(e) => update({ lookup: e.target.checked })}
                  />
                  Look up new paper identifiers online when syncing
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={auto}
                    onChange={(e) => setAuto(e.target.checked)}
                  />
                  Send new papers for automatic review during this sync
                </label>
                {auto && (
                  <small>
                    Includes bulk imports. Extracted text goes to{" "}
                    {form.model || "the selected model"}. API charges may apply.
                  </small>
                )}
              </>
            )}
            {tab === 2 && (
              <>
                <p>
                  Rank arXiv and bioRxiv papers using comma-separated interests. Ranking runs
                  locally.
                </p>
                {(["Core", "Adjacent", "Explore"] as const).map((k) => (
                  <label key={k}>
                    {k}
                    <textarea
                      rows={3}
                      value={form[k]}
                      onChange={(e) => update({ [k]: e.target.value })}
                    />
                  </label>
                ))}
                <label>
                  <input
                    type="checkbox"
                    checked={form.daily}
                    onChange={(e) => update({ daily: e.target.checked })}
                  />
                  Fetch public feeds daily while Noetic is open
                </label>
                <small>
                  Open Daily digest to read recommendations and adjust the number of papers per
                  tier.
                </small>
              </>
            )}
          </>
        )}
      </fieldset>
      {error && <div role="alert">{error}</div>}
      {(busy || result) && (
        <div className="prefResult" role="status">
          {busy ? <LoaderCircle className="spin" /> : <Check />}
          {busy || result}
        </div>
      )}
      <div className="prefFoot">
        <button disabled={!!busy} onClick={close}>
          Cancel
        </button>
        {tab === 1 && (
          <button disabled={!!busy || !!needsTest} onClick={() => submit("sync")}>
            Save &amp; sync
          </button>
        )}
        <button
          className="pdf"
          disabled={!!busy || !!needsTest || !form || auto}
          onClick={() => submit("save")}
        >
          Save preferences
        </button>
      </div>
    </dialog>
  );
}
