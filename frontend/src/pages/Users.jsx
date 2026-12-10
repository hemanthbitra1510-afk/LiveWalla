import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import { useAuth } from '../api/auth'
import { useToast } from '../components/Toast'
import Modal from '../components/Modal'
import Confirm from '../components/Confirm'
import { PageHead, Avatar } from '../components/Brand'
import Icon from '../components/Icon'

const BLANK = { name: '', email: '', password: '', role: 'viewer', enabled: 1 }

export default function Users() {
  const { user } = useAuth()
  const { push } = useToast()
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(BLANK)
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(null)

  const load = () => {
    setLoading(true)
    api.get('/users')
      .then(({ data }) => setRows(data.data || []))
      .catch((e) => push(errorText(e), 'error'))
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const save = async () => {
    setBusy(true)
    try {
      if (editing === 'new') { await api.post('/users', form); push('User added') }
      else { await api.put(`/users/${editing.id}`, form); push('User updated') }
      setEditing(null); load()
    } catch (e) { push(errorText(e), 'error') } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try { await api.delete(`/users/${confirm.id}`); push('User removed'); setConfirm(null); load() }
    catch (e) { push(errorText(e), 'error') } finally { setBusy(false) }
  }

  return (
    <>
      <PageHead title="Users"
        actions={
          <button className="btn btn-primary" onClick={() => { setForm(BLANK); setEditing('new') }}>
            <Icon name="user-plus" size={17} />Add user
          </button>
        }>
        Who can access this account.
      </PageHead>

      <div className="card">
        {loading ? <div className="loading"><div className="spinner" />Loading…</div> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th></th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <span className="who">
                        <Avatar name={r.name} size="sm" />
                        <span className="strong">{r.name}</span>
                        {r.id === user?.id && <span className="muted small">(you)</span>}
                      </span>
                    </td>
                    <td className="small">{r.email}</td>
                    <td><span className="badge badge-brand cap">{r.role}</span></td>
                    <td>
                      <span className={`badge ${r.enabled ? 'badge-ok' : 'badge-off'}`}>
                        {r.enabled ? 'Active' : 'Disabled'}
                      </span>
                    </td>
                    <td className="actions">
                      <button className="btn btn-ghost btn-sm"
                        onClick={() => { setForm({ ...BLANK, ...r, password: '' }); setEditing(r) }}>
                        <Icon name="pencil" size={15} />Edit
                      </button>{' '}
                      {r.id !== user?.id && r.role !== 'owner' && (
                        <button className="btn btn-danger btn-sm" onClick={() => setConfirm(r)}>
                          <Icon name="trash" size={15} />Remove
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {editing && (
        <Modal title={editing === 'new' ? 'Add user' : `Edit ${editing.name}`}
          onClose={() => setEditing(null)}
          footer={
            <>
              <button className="btn btn-ghost" onClick={() => setEditing(null)} disabled={busy}>Cancel</button>
              <button className="btn btn-primary" onClick={save} disabled={busy}>
                {busy ? 'Saving…' : 'Save'}
              </button>
            </>
          }>
          <div className="form-grid">
            <div className="field">
              <label className="form-label">Name</label>
              <input className="form-control" value={form.name} onChange={(e) => set('name', e.target.value)} />
            </div>
            {editing === 'new' && (
              <div className="field">
                <label className="form-label">Email</label>
                <input className="form-control" type="email" value={form.email}
                  onChange={(e) => set('email', e.target.value)} />
              </div>
            )}
            <div className="field">
              <label className="form-label">
                Password {editing !== 'new' && <span className="muted">(blank = keep)</span>}
              </label>
              <input className="form-control" type="password" value={form.password}
                onChange={(e) => set('password', e.target.value)} />
            </div>
            <div className="field">
              <label className="form-label">Role</label>
              <select className="form-control" value={form.role} onChange={(e) => set('role', e.target.value)}>
                <option value="viewer">Viewer — watch only</option>
                <option value="manager">Manager — watch, add and edit</option>
                <option value="owner">Owner — full control</option>
              </select>
            </div>
          </div>
        </Modal>
      )}

      {confirm && (
        <Confirm title="Remove user?" confirmLabel="Remove"
          message={`${confirm.name} will lose access immediately.`}
          onConfirm={remove} onClose={() => setConfirm(null)} busy={busy} />
      )}
    </>
  )
}
