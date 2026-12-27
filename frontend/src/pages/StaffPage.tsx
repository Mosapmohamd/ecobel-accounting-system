import { useCallback, useEffect, useState } from 'react';
import Modal from '../components/Modal';
import { useToast } from '../lib/toast';
import { useAuth } from '../context/AuthContext';
import { apiErrorMessage, staffApi, type StaffAccount } from '../lib/api';
import { generatePassword, isValidStaffUsername, STAFF_PASSWORD_MIN } from '../lib/passwords';
import { ROLE_LABELS, type StaffRole } from '../lib/roles';
import { useConfirm } from '../lib/useConfirm';

const ROLES: StaffRole[] = ['orders', 'admin'];
const ROLE_HINTS: Record<StaffRole, string> = {
  orders: 'يفتح طلبات الموقع ومرتجعاتها بس',
  admin: 'يفتح كل صفحات اللوحة ويدير الحسابات',
};

function PasswordField({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  return (
    <div className="field" style={{ marginBottom: 14 }}>
      <label htmlFor={id}>كلمة المرور ({STAFF_PASSWORD_MIN} حروف أو أرقام على الأقل)</label>
      <div style={{ display: 'flex', gap: 8 }}>
        <input
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete="off"
          spellCheck={false}
          dir="ltr"
          style={{ flex: 1 }}
          required
        />
        <button type="button" className="btn btn-secondary" onClick={() => onChange(generatePassword())}>
          توليد
        </button>
      </div>
      <span className="field-hint">سلّمها للموظف بنفسك — مش هتظهر تاني بعد الحفظ.</span>
    </div>
  );
}

function AddModal({ onClose, onSaved }: { onClose: () => void; onSaved: (a: StaffAccount) => void }) {
  const [username, setUsername] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState<StaffRole>('orders');
  const [password, setPassword] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const name = username.trim();
    if (!isValidStaffUsername(name)) {
      setError('اسم المستخدم 3 إلى 32 حرف إنجليزي صغير أو أرقام أو . _ - بدون مسافات');
      return;
    }
    if (password.length < STAFF_PASSWORD_MIN) {
      setError(`كلمة المرور لازم تكون ${STAFF_PASSWORD_MIN} حروف أو أرقام على الأقل`);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      onSaved(await staffApi.create({ username: name, password, full_name: fullName.trim() || undefined, role }));
    } catch (err) {
      setError(apiErrorMessage(err, 'تعذر إنشاء الحساب'));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal title="حساب موظف جديد" onClose={() => !saving && onClose()}>
      <form onSubmit={handleSubmit} noValidate>
        {error && <div className="error-banner" role="alert">{error}</div>}
        <div className="field" style={{ marginBottom: 14 }}>
          <label htmlFor="st-username">اسم المستخدم (للدخول)</label>
          <input
            id="st-username"
            value={username}
            onChange={(e) => setUsername(e.target.value.toLowerCase())}
            maxLength={32}
            autoComplete="off"
            dir="ltr"
            required
            autoFocus
            aria-describedby="st-username-hint"
          />
          <span id="st-username-hint" className="field-hint">حروف إنجليزية صغيرة وأرقام و . _ - بدون مسافات.</span>
        </div>
        <div className="field" style={{ marginBottom: 14 }}>
          <label htmlFor="st-fullname">الاسم (اختياري)</label>
          <input id="st-fullname" value={fullName} onChange={(e) => setFullName(e.target.value)} maxLength={200} />
        </div>
        <div className="field" style={{ marginBottom: 14 }}>
          <label htmlFor="st-role">الصلاحية</label>
          <select id="st-role" value={role} onChange={(e) => setRole(e.target.value as StaffRole)} aria-describedby="st-role-hint">
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
          </select>
          <span id="st-role-hint" className="field-hint">{ROLE_HINTS[role]}</span>
        </div>
        <PasswordField id="st-password" value={password} onChange={setPassword} />
        <div className="modal-actions">
          <button className="btn btn-primary" type="submit" disabled={saving}>{saving ? 'جاري الحفظ...' : 'إنشاء الحساب'}</button>
          <button className="btn btn-secondary" type="button" onClick={onClose} disabled={saving}>إلغاء</button>
        </div>
      </form>
    </Modal>
  );
}

function ResetPasswordModal({ account, onClose, onSaved }: { account: StaffAccount; onClose: () => void; onSaved: () => void }) {
  const [password, setPassword] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < STAFF_PASSWORD_MIN) {
      setError(`كلمة المرور لازم تكون ${STAFF_PASSWORD_MIN} حروف أو أرقام على الأقل`);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await staffApi.resetPassword(account.id, password);
      onSaved();
    } catch (err) {
      setError(apiErrorMessage(err, 'تعذر تغيير كلمة المرور'));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal title={`كلمة مرور جديدة — ${account.username}`} onClose={() => !saving && onClose()}>
      <form onSubmit={handleSubmit} noValidate>
        {error && <div className="error-banner" role="alert">{error}</div>}
        <PasswordField id="st-new-password" value={password} onChange={setPassword} />
        <p className="field-hint" style={{ marginTop: 0 }}>
          لو الموظف كان داخل بالفعل، جلسته الحالية بتفضل لحد ما تخلص (24 ساعة). لو عايز تقفلها فورًا امسح الحساب واعمله من جديد.
        </p>
        <div className="modal-actions">
          <button className="btn btn-primary" type="submit" disabled={saving}>{saving ? 'جاري الحفظ...' : 'حفظ كلمة المرور'}</button>
          <button className="btn btn-secondary" type="button" onClick={onClose} disabled={saving}>إلغاء</button>
        </div>
      </form>
    </Modal>
  );
}

export default function StaffPage() {
  const { username: me } = useAuth();
  const toast = useToast();
  const confirmDialog = useConfirm();
  const [accounts, setAccounts] = useState<StaffAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [resetting, setResetting] = useState<StaffAccount | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    staffApi
      .list()
      .then((rows) => {
        setAccounts(rows);
        setError(null);
      })
      .catch((err) => setError(apiErrorMessage(err, 'تعذر تحميل الحسابات')))
      .finally(() => setLoading(false));
  }, []);
  useEffect(load, [load]);

  async function changeRole(account: StaffAccount, role: StaffRole) {
    if (role === account.role) return;
    try {
      await staffApi.update(account.id, { role });
      toast(`تم تغيير صلاحية «${account.username}» إلى ${ROLE_LABELS[role]}`);
    } catch (err) {
      setError(apiErrorMessage(err, 'تعذر تغيير الصلاحية'));
    }
    load();
  }

  function remove(account: StaffAccount) {
    confirmDialog.ask({
      title: `حذف حساب «${account.username}»؟`,
      message: 'الموظف مش هيقدر يدخل اللوحة تاني، وجلسته الحالية بتقفل فورًا. سجل العمليات القديمة بيفضل زي ما هو.',
      confirmLabel: 'حذف الحساب',
      danger: true,
      action: async () => {
        await staffApi.remove(account.id);
        toast(`تم حذف «${account.username}»`);
        load();
      },
    });
  }

  return (
    <div>
      {confirmDialog.dialog}
      {adding && (
        <AddModal
          onClose={() => setAdding(false)}
          onSaved={(a) => {
            setAdding(false);
            toast(`تم إنشاء حساب «${a.username}» — سلّم كلمة المرور للموظف`);
            load();
          }}
        />
      )}
      {resetting && (
        <ResetPasswordModal
          account={resetting}
          onClose={() => setResetting(null)}
          onSaved={() => {
            toast(`تم تغيير كلمة مرور «${resetting.username}»`);
            setResetting(null);
          }}
        />
      )}
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2>حسابات الموظفين</h2>
            <div className="sub" style={{ fontSize: 12.5, color: 'var(--color-ink-muted)', marginTop: 2 }}>
              مين يقدر يدخل اللوحة وإيه اللي يفتحه
            </div>
          </div>
          <button className="btn btn-primary" onClick={() => setAdding(true)}>+ حساب جديد</button>
        </div>

        {error && <div className="error-banner" role="alert" style={{ margin: '16px 22px' }}>{error}</div>}

        {loading ? (
          <div className="empty-state" role="status">جاري التحميل...</div>
        ) : accounts.length === 0 ? (
          <div className="empty-state">مفيش حسابات.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>اسم المستخدم</th>
                <th>الاسم</th>
                <th>الصلاحية</th>
                <th><span className="sr-only">إجراءات</span></th>
              </tr>
            </thead>
            <tbody>
              {accounts.map((a) => {
                const isMe = a.username === me;
                return (
                  <tr key={a.id}>
                    <td style={{ fontWeight: 600 }} dir="ltr">
                      {a.username}
                      {isMe && <span className="role-tag" style={{ marginInlineStart: 8 }}>أنت</span>}
                    </td>
                    <td>{a.full_name || '—'}</td>
                    <td>
                      {isMe ? (
                        ROLE_LABELS[a.role]
                      ) : (
                        <select
                          aria-label={`صلاحية ${a.username}`}
                          value={a.role}
                          onChange={(e) => changeRole(a, e.target.value as StaffRole)}
                          style={{ border: '1px solid var(--color-line)', borderRadius: 6, padding: '5px 8px', fontSize: 13 }}
                        >
                          {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                        </select>
                      )}
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 8 }}>
                        <button className="btn" style={{ padding: '5px 10px', fontSize: 12.5 }} onClick={() => setResetting(a)}>
                          كلمة مرور جديدة
                        </button>
                        {!isMe && (
                          <button
                            className="btn"
                            style={{ padding: '5px 10px', fontSize: 12.5, background: 'var(--color-error-tint)', color: 'var(--color-error)' }}
                            onClick={() => remove(a)}
                          >
                            حذف
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
