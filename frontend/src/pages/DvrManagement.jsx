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
  name: '', brand: 'dahua', location: '', public_ip: '', local_ip: '',
  rtsp_port: 554, http_port: 8080, site_scheme: 'http',
  stream_host: '', stream_port: 8888, stream_scheme: 'https',
  username: 'admin', password: '', channels: 8, notes: '', enabled: 1,
}

const BRANDS = ['dahua', 'hikvision', 'cpplus', 'cpplus_new', 'uniview', 'secureye', 'generic']
const BRAND_LABEL = { cpplus_new: 'cpplus_new (CP Plus, new firmware)' }

export default function DvrManagement() {
  const { isOwner, canManage } = useAuth()
  const { push } = useToast()
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [q, setQ] = useState('')
  // Recorders are added only by the Setup app; this page edits existing ones.
  const [editing, setEditing] = useState(null)   // null | row
  const [form, setForm] = useState(BLANK)
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(null)

  const load = () => {
    setLoading(true)
    api.get('/dvrs', { params: q ? { q } : {} })
      .then(({ data }) => setRows(data.data || []))
      .catch((e) => push(errorText(e), 'error'))
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))
  const openEdit = (r) => { setForm({ ...BLANK, ...r, password: '' }); setEditing(r) }

  const save = async () => {
    setBusy(true)
    try {
      await api.put(`/dvrs/${editing.id}`, form)
      push('Recorder updated')
      setEditing(null); load()
    } catch (e) { push(errorText(e), 'error') } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.delete(`/dvrs/${confirm.id}`)
      push('Recorder deleted'); setConfirm(null); load()
    } catch (e) { push(errorText(e), 'error') } finally { setBusy(false) }
  }

  return (
    <>
      <PageHead title="Recorders"
        actions={
          <div className="input-icon" style={{ width: 240 }}>
            <Icon name="search" />
            <input className="form-control" placeholder="Search…"
              value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && load()} />
          </div>
        }>
        The DVR/NVR or site PC each camera connects through.
      </PageHead>

      <div className="card">
        {loading ? <div className="loading"><div className="spinner" />Loading…</div>
          : rows.length === 0 ? (
            <div className="empty">
              <div className="empty-ico"><Icon name="server" size={26} /></div>
              <h3>No recorders yet</h3>
              <p className="muted">
                Run the Camera Setup app at your site — it adds the recorder here automatically.
              </p>
              {canManage && <div style={{ marginTop: 10 }}><DownloadButton /></div>}
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Name</th><th>Location</th><th>Brand</th>
                    <th>Stream address</th><th>Status</th>
                    {canManage && <th></th>}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id}>
                      <td className="strong">{r.name}</td>
                      <td>{r.location}</td>
                      <td className="small muted">{r.brand}</td>
                      <td className="mono small">
                        {r.public_ip || r.local_ip
                          ? `${r.site_scheme}://${r.public_ip || r.local_ip}:${r.http_port}`
                          : <span className="muted">not set</span>}
                      </td>
                      <td>
                        <span className={`badge ${r.enabled ? 'badge-ok' : 'badge-off'}`}>
                          {r.enabled ? 'Active' : 'Disabled'}
                        </span>
                      </td>
                      {canManage && (
                        <td className="actions">
                          <button className="btn btn-ghost btn-sm" onClick={() => openEdit(r)}>
                            <Icon name="pencil" size={15} />Edit
                          </button>{' '}
                          {/* Deleting is owner-only. */}
                          {isOwner && (
                            <button className="btn btn-danger btn-sm" onClick={() => setConfirm(r)}>
                              <Icon name="trash" size={15} />Delete
                            </button>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      </div>

      {editing && (
        <Modal wide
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
              <label className="form-label">Name</label>
              <input className="form-control" value={form.name}
                onChange={(e) => set('name', e.target.value)} placeholder="Office NVR" />
            </div>
            <div className="field">
              <label className="form-label">Location</label>
              <input className="form-control" value={form.location}
                onChange={(e) => set('location', e.target.value)} placeholder="Head Office" />
              <span className="hint">Cameras are grouped by this in Live View.</span>
            </div>
            <div className="field">
              <label className="form-label">Brand</label>
              <select className="form-control" value={form.brand} onChange={(e) => set('brand', e.target.value)}>
                {BRANDS.map((b) => <option key={b} value={b}>{BRAND_LABEL[b] || b}</option>)}
              </select>
            </div>
            <div className="field">
              <label className="form-label">Channels</label>
              <input className="form-control" type="number" min="1" value={form.channels}
                onChange={(e) => set('channels', +e.target.value)} />
            </div>
          </div>

          <h3 className="form-section">Where viewers watch from</h3>
          <p className="hint" style={{ marginTop: -6 }}>
            The public address serving the video. Use the site's public IP with port 8080,
            or your streaming server for sites without a public IP.
          </p>
          <div className="form-grid">
            <div className="field">
              <label className="form-label">Public IP / hostname</label>
              <input className="form-control mono" value={form.public_ip}
                onChange={(e) => set('public_ip', e.target.value)} placeholder="103.203.172.28" />
            </div>
            <div className="field">
              <label className="form-label">HTTP port</label>
              <input className="form-control mono" type="number" value={form.http_port}
                onChange={(e) => set('http_port', +e.target.value)} />
            </div>
            <div className="field">
              <label className="form-label">Scheme</label>
              <select className="form-control" value={form.site_scheme}
                onChange={(e) => set('site_scheme', e.target.value)}>
                <option value="http">http</option>
                <option value="https">https</option>
              </select>
              <span className="hint">Use https when the site has an SSL certificate.</span>
            </div>
          </div>

          <h3 className="form-section">Streaming server (for viewing from anywhere)</h3>
          <p className="hint" style={{ marginTop: -6 }}>
            Optional. If the site pushes its streams to a VPS (e.g.
            stream.norisvue.com), enter it here and preview works from any
            location. Leave blank to serve from the Public IP above (on-site / same network only).
          </p>
          <div className="form-grid">
            <div className="field">
              <label className="form-label">Stream host</label>
              <input className="form-control mono" value={form.stream_host}
                onChange={(e) => set('stream_host', e.target.value)}
                placeholder="stream.norisvue.com" />
            </div>
            <div className="field">
              <label className="form-label">Stream port</label>
              <input className="form-control mono" type="number" value={form.stream_port}
                onChange={(e) => set('stream_port', +e.target.value)} />
              <span className="hint">MediaMTX HLS is 8888 by default.</span>
            </div>
            <div className="field">
              <label className="form-label">Scheme</label>
              <select className="form-control" value={form.stream_scheme}
                onChange={(e) => set('stream_scheme', e.target.value)}>
                <option value="https">https</option>
                <option value="http">http</option>
              </select>
              <span className="hint">https is required when the app is on https.</span>
            </div>
          </div>

          <h3 className="form-section">Camera connection (used on site)</h3>
          <p className="hint" style={{ marginTop: -6 }}>
            How the site PC reaches the recorder on the local network.
          </p>
          <div className="form-grid">
            <div className="field">
              <label className="form-label">Local IP</label>
              <input className="form-control mono" value={form.local_ip}
                onChange={(e) => set('local_ip', e.target.value)} placeholder="192.168.0.108" />
            </div>
            <div className="field">
              <label className="form-label">RTSP port</label>
              <input className="form-control mono" type="number" value={form.rtsp_port}
                onChange={(e) => set('rtsp_port', +e.target.value)} />
            </div>
            <div className="field">
              <label className="form-label">Username</label>
              <input className="form-control" value={form.username}
                onChange={(e) => set('username', e.target.value)} />
            </div>
            <div className="field">
              <label className="form-label">
                Password <span className="muted">(leave blank to keep)</span>
              </label>
              <input className="form-control" type="password" value={form.password}
                onChange={(e) => set('password', e.target.value)} />
            </div>
          </div>

          <div className="field" style={{ marginTop: 14 }}>
            <label className="form-label">Notes</label>
            <textarea className="form-control" value={form.notes || ''}
              onChange={(e) => set('notes', e.target.value)} />
          </div>
        </Modal>
      )}

      {confirm && (
        <Confirm
          title="Delete recorder?"
          message={`"${confirm.name}" and all of its cameras will be removed. This cannot be undone.`}
          onConfirm={remove} onClose={() => setConfirm(null)} busy={busy}
        />
      )}
    </>
  )
}
