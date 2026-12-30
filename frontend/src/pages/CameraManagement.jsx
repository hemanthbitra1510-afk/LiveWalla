import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import { useAuth } from '../api/auth'
import { useToast } from '../components/Toast'
import Modal from '../components/Modal'
import Confirm from '../components/Confirm'
import { DownloadButton } from '../components/SetupDownload'
import { PageHead } from '../components/Brand'
import Icon from '../components/Icon'

const BLANK = {
  dvr_id: '', camera_ip: '', name: '', channel_no: 1, stream_type: 'main',
  stream_name: '', location: '', enabled: 1,
}

export default function CameraManagement() {
  const { isOwner, canManage } = useAuth()
  const { push } = useToast()
  const [rows, setRows] = useState([])
  const [dvrs, setDvrs] = useState([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('')
  const [q, setQ] = useState('')
  // Cameras are added only by the Setup app; this page edits existing ones.
  const [editing, setEditing] = useState(null)   // null | row
  const [form, setForm] = useState(BLANK)
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(null)
  const [setup, setSetup] = useState(null)

  const load = () => {
    setLoading(true)
    const params = {}
    if (filter) params.dvr_id = filter
    if (q) params.q = q
    api.get('/cameras', { params })
      .then(({ data }) => setRows(data.data || []))
      .catch((e) => push(errorText(e), 'error'))
      .finally(() => setLoading(false))
  }

  useEffect(() => { api.get('/dvrs').then(({ data }) => setDvrs(data.data || [])).catch(() => {}) }, [])
  useEffect(load, [filter])

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))
  const openEdit = (r) => { setForm({ ...BLANK, ...r }); setEditing(r) }

  const save = async () => {
    setBusy(true)
    try {
      await api.put(`/cameras/${editing.id}`, form); push('Camera updated')
      setEditing(null); load()
    } catch (e) { push(errorText(e), 'error') } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try { await api.delete(`/cameras/${confirm.id}`); push('Camera deleted'); setConfirm(null); load() }
    catch (e) { push(errorText(e), 'error') } finally { setBusy(false) }
  }

  const showSetup = async (r) => {
    try {
      const { data } = await api.get(`/cameras/${r.id}/setup`)
      setSetup({ camera: r, ...data.data })
    } catch (e) { push(errorText(e), 'error') }
  }

  const copy = (text) => {
    navigator.clipboard?.writeText(text).then(
      () => push('Copied to clipboard'),
      () => push('Could not copy', 'error')
    )
  }

  return (
    <>
      <PageHead title="Cameras"
        actions={<>
          <select className="form-control" style={{ width: 190 }}
            value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">All recorders</option>
            {dvrs.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <div className="input-icon" style={{ width: 220 }}>
            <Icon name="search" />
            <input className="form-control" placeholder="Search…"
              value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && load()} />
          </div>
        </>}>
        {rows.length} camera{rows.length === 1 ? '' : 's'} configured.
      </PageHead>

      {!dvrs.length && !loading && (
        <div className="card empty">
          <div className="empty-ico"><Icon name="server" size={26} /></div>
          <h3>No cameras yet</h3>
          <p className="muted">
            Run the Camera Setup app at your site — it adds the recorder and its cameras here automatically.
          </p>
          {canManage && <div style={{ marginTop: 10 }}><DownloadButton /></div>}
        </div>
      )}

      {!!dvrs.length && (
        <div className="card">
          {loading ? <div className="loading"><div className="spinner" />Loading…</div>
            : rows.length === 0 ? (
              <div className="empty">
                <div className="empty-ico"><Icon name="cctv" size={26} /></div>
                <h3>No cameras yet</h3>
                <p className="muted">
                  Run the Camera Setup app at your site — it adds your cameras here automatically.
                </p>
                {canManage && <div style={{ marginTop: 10 }}><DownloadButton /></div>}
              </div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th><th>Location</th><th>Recorder</th>
                      <th>IP</th><th>Ch</th><th>Stream name</th><th>Status</th><th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.id}>
                        <td className="strong">{r.name}</td>
                        <td className="small">{r.location || '—'}</td>
                        <td className="small muted">{r.dvr_name}</td>
                        <td className="mono small">{r.camera_ip || '—'}</td>
                        <td className="mono small">{r.channel_no}</td>
                        <td className="mono small">{r.stream_name}</td>
                        <td>
                          <span className={`badge ${r.enabled ? 'badge-ok' : 'badge-off'}`}>
                            {r.enabled ? 'Enabled' : 'Off'}
                          </span>
                        </td>
                        <td className="actions">
                          {/* Setup shows the recorder password, and deleting is
                              permanent — both stay owner-only. */}
                          {isOwner && (
                            <><button className="btn btn-ghost btn-sm" onClick={() => showSetup(r)}><Icon name="terminal" size={15} />Setup</button>{' '}</>
                          )}
                          {canManage && (
                            <button className="btn btn-ghost btn-sm" onClick={() => openEdit(r)}><Icon name="pencil" size={15} />Edit</button>
                          )}{' '}
                          {isOwner && (
                            <button className="btn btn-danger btn-sm" onClick={() => setConfirm(r)}><Icon name="trash" size={15} />Delete</button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
        </div>
      )}

      {editing && (
        <Modal
          title={`Edit ${editing.name}`}
          onClose={() => setEditing(null)}
          footer={
            <>
              <button className="btn btn-ghost" onClick={() => setEditing(null)} disabled={busy}>Cancel</button>
              <button className="btn btn-primary" onClick={save} disabled={busy}>
                {busy ? 'Saving…' : 'Save changes'}
              </button>
            </>
          }
        >
          <div className="form-grid">
            <div className="field">
              <label className="form-label">Camera name</label>
              <input className="form-control" value={form.name}
                onChange={(e) => set('name', e.target.value)} placeholder="Front Gate" />
              <span className="hint">What people see in Live View.</span>
            </div>
            <div className="field">
              <label className="form-label">Camera IP</label>
              <input className="form-control mono" value={form.camera_ip || ''}
                onChange={(e) => set('camera_ip', e.target.value)} placeholder="192.168.0.12" />
              <span className="hint">The camera's own address. NorisVue on the site PC moves to it within a few minutes. Leave blank if it sits behind the recorder.</span>
            </div>
            <div className="field">
              <label className="form-label">Channel</label>
              <input className="form-control mono" type="number" min="1" value={form.channel_no}
                onChange={(e) => set('channel_no', +e.target.value)} />
              <span className="hint">Which recorder channel this camera is on.</span>
            </div>
            <div className="field">
              <label className="form-label">Quality</label>
              <select className="form-control" value={form.stream_type}
                onChange={(e) => set('stream_type', e.target.value)}>
                <option value="main">Main — full resolution</option>
                <option value="sub">Sub — lighter, less bandwidth</option>
              </select>
            </div>
            <div className="field">
              <label className="form-label">Stream name</label>
              <input className="form-control mono" value={form.stream_name}
                onChange={(e) => set('stream_name', e.target.value)} placeholder="leave blank to generate" />
              <span className="hint">Must match the folder on the site PC. Letters, numbers, _ and - only.</span>
            </div>
            <div className="field">
              <label className="form-label">Location</label>
              <input className="form-control" value={form.location || ''}
                onChange={(e) => set('location', e.target.value)} placeholder="same as recorder" />
            </div>
          </div>

          <label className="row small" style={{ marginTop: 16, gap: 10, cursor: 'pointer' }}>
            <input type="checkbox" checked={!!form.enabled}
              onChange={(e) => set('enabled', e.target.checked ? 1 : 0)} />
            Show this camera in Live View
          </label>
        </Modal>
      )}

      {setup && (
        <Modal wide title={`Set up ${setup.camera.name}`} onClose={() => setSetup(null)}
          footer={<button className="btn btn-primary" onClick={() => setSetup(null)}>Done</button>}>
          <p className="muted small" style={{ marginTop: 0 }}>
            Easiest way: run the <strong>NORIS Camera Setup</strong> tool on the site PC and
            sign in — it does all of this automatically. Prefer to do it by hand? Use these values.
          </p>

          <div className="stack" style={{ marginTop: 16 }}>
            <div>
              <label className="form-label">1 · Create this folder</label>
              <div className="copy-row">
                <div className="code">D:\LiveStreaming\{setup.folder}</div>
                <button className="btn btn-ghost btn-sm" onClick={() => copy(`D:\\LiveStreaming\\${setup.folder}`)}><Icon name="copy" size={15} />Copy</button>
              </div>
            </div>

            <div>
              <label className="form-label">2 · Run this command (keep the window open)</label>
              <div className="copy-row">
                <div className="code">{buildCmd(setup)}</div>
                <button className="btn btn-ghost btn-sm" onClick={() => copy(buildCmd(setup))}><Icon name="copy" size={15} />Copy</button>
              </div>
            </div>

            <div>
              <label className="form-label">3 · The camera then plays at</label>
              <div className="copy-row">
                <div className="code">{setup.hls_url || 'set the recorder\u2019s public address first'}</div>
                {setup.hls_url && <button className="btn btn-ghost btn-sm" onClick={() => copy(setup.hls_url)}><Icon name="copy" size={15} />Copy</button>}
              </div>
            </div>
          </div>
        </Modal>
      )}

      {confirm && (
        <Confirm title="Delete camera?"
          message={`"${confirm.name}" will be removed from your account.`}
          onConfirm={remove} onClose={() => setConfirm(null)} busy={busy} />
      )}
    </>
  )
}

function buildCmd(s) {
  return `ffmpeg -rtsp_transport tcp -fflags +genpts -i "${s.rtsp_url}" ` +
    `-map 0:v:0 -c:v libx264 -preset veryfast -tune zerolatency ` +
    `-g 50 -keyint_min 50 -sc_threshold 0 -an -f hls -hls_time 2 -hls_list_size 6 ` +
    `-hls_flags delete_segments+append_list+omit_endlist+independent_segments ` +
    `"D:\\LiveStreaming\\${s.folder}\\index.m3u8"`
}
