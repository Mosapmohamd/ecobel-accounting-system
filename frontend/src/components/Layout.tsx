import { Suspense, useEffect, useRef, useState } from 'react';
import { Navigate, NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { canOpen, homeFor, isReadOnly, ROLE_LABELS } from '../lib/roles';

const navItems = [
  {
    group: null,
    items: [{ to: '/', label: 'لوحة التحكم', icon: DashboardIcon, end: true }],
  },
  {
    group: 'المخزون والمبيعات',
    items: [
      { to: '/products', label: 'المنتجات والمخزون', icon: BoxIcon },
      { to: '/categories', label: 'الفئات', icon: TagIcon },
      { to: '/b2b', label: 'مبيعات الجملة B2B', icon: CartIcon },
      { to: '/free-distribution', label: 'التوزيع المجاني', icon: GiftIcon },
    ],
  },
  {
    group: 'الحسابات',
    items: [
      { to: '/finance', label: 'المصروفات والإيرادات', icon: MoneyIcon },
      { to: '/reports', label: 'التقارير', icon: ReportIcon },
    ],
  },
  {
    group: 'المتجر الإلكتروني',
    items: [
      { to: '/online-orders', label: 'طلبات الموقع', icon: TruckIcon },
      { to: '/merchandising', label: 'واجهة المتجر', icon: StarIcon },
      { to: '/offers', label: 'العروض', icon: TagIcon },
      { to: '/routines', label: 'الروتين', icon: SparkleIcon },
      { to: '/coupons', label: 'الكوبونات', icon: TagIcon },
      { to: '/shipping-rates', label: 'أسعار الشحن', icon: TruckIcon },
      { to: '/reviews', label: 'تقييمات المنتجات', icon: StarIcon },
      { to: '/sales-analytics', label: 'تحليلات المبيعات', icon: ChartIcon },
    ],
  },
  {
    group: 'الإعدادات',
    items: [
      { to: '/settings/integrations', label: 'التكاملات', icon: PlugIcon },
      { to: '/settings/staff', label: 'حسابات الموظفين', icon: UsersIcon },
    ],
  },
];

/** One line under each page's title in the top bar. */
const pageSubtitles: Record<string, string> = {
  '/': 'نظرة عامة على الطلبات والمبيعات والمخزون',
  '/products': 'الأسعار والكميات والصور لكل منتج',
  '/categories': 'تنظيم المنتجات في فئات',
  '/b2b': 'أوردرات الجملة والتجار',
  '/free-distribution': 'العينات والهدايا اللي خرجت من المخزون',
  '/finance': 'تسجيل المصروفات والإيرادات',
  '/reports': 'تقارير قابلة للتصدير',
  '/online-orders': 'تجهيز وشحن طلبات الموقع',
  '/merchandising': 'اللي بيظهر على الصفحة الرئيسية للموقع',
  '/offers': 'العروض والخصومات على الموقع',
  '/routines': 'روتينات المنتجات الجاهزة',
  '/coupons': 'كوبونات الخصم',
  '/shipping-rates': 'أسعار الشحن لكل محافظة',
  '/reviews': 'مراجعة تقييمات العملاء قبل النشر',
  '/sales-analytics': 'أداء المبيعات والمنتجات',
  '/settings/integrations': 'ربط الموقع بالخدمات الخارجية',
  '/settings/staff': 'مين يدخل اللوحة وإيه اللي يفتحه',
};

/** The current page's nav entry: exact match for "/", otherwise the longest matching prefix. */
function currentPage(pathname: string): { title: string; sub: string } {
  const items = navItems.flatMap((section) => section.items);
  const item =
    pathname === '/'
      ? items.find((i) => i.to === '/')
      : items
          .filter((i) => i.to !== '/' && (pathname === i.to || pathname.startsWith(i.to + '/')))
          .sort((a, b) => b.to.length - a.to.length)[0];
  return { title: item?.label ?? 'لوحة التحكم', sub: (item && pageSubtitles[item.to]) ?? '' };
}

export default function Layout() {
  const { username, role, permissions, logout } = useAuth();
  const initial = (username || 'M').charAt(0).toUpperCase();
  const location = useLocation();
  const page = currentPage(location.pathname);

  useEffect(() => {
    document.title = `${page.title} — Eco Bel`;
  }, [page.title]);

  // Below 900px the sidebar is an off-canvas panel opened from the top bar.
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const sidebar = useRef<HTMLElement>(null);

  // Close after navigating (the chosen page is what the user wants to see).
  const [lastPath, setLastPath] = useState(location.pathname);
  if (location.pathname !== lastPath) {
    setLastPath(location.pathname);
    setMenuOpen(false);
  }

  useEffect(() => {
    if (!menuOpen) return;
    sidebar.current?.querySelector<HTMLElement>('a')?.focus();
    const button = menuButton.current;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMenuOpen(false);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      button?.focus();
    };
  }, [menuOpen]);

  // Only the pages this account may open (the API refuses the rest anyway).
  // Until the role is known (a session from before roles, checked on load)
  // the menu stays whole: every such account is an admin.
  const sections = navItems
    .map((section) => ({ ...section, items: section.items.filter((item) => !role || canOpen(role, item.to, permissions)) }))
    .filter((section) => section.items.length > 0);

  // An account that opens a page it can't use (a bookmark, the dashboard after
  // sign-in) goes to its own home instead of a page full of errors.
  const blocked = !!role && !canOpen(role, location.pathname, permissions);
  if (blocked && canOpen(role, homeFor(role, permissions), permissions)) {
    return <Navigate to={homeFor(role, permissions)} replace />;
  }

  return (
    <div className="shell">
      {menuOpen && <div className="sidebar-backdrop" onClick={() => setMenuOpen(false)} aria-hidden="true" />}
      <aside id="admin-sidebar" ref={sidebar} className={'sidebar' + (menuOpen ? ' open' : '')} aria-label="القائمة">
        <div className="logo">
          {/* Decorative: the brand name follows as text. */}
          <img src="/logo/ecobel-mark-white.png" alt="" style={{ height: 26, width: 'auto' }} /> Eco Bel
        </div>
        {sections.map((section, i) => (
          <div className="nav-group" key={i}>
            {section.group && <div className="nav-label">{section.group}</div>}
            {section.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={'end' in item && item.end === true}
                className={({ isActive }) => 'nav-item' + (isActive ? ' active' : '')}
              >
                <item.icon /> {item.label}
              </NavLink>
            ))}
          </div>
        ))}
      </aside>

      <main className="main">
        <div className="topbar">
          <button
            ref={menuButton}
            type="button"
            className="menu-btn"
            aria-label={menuOpen ? 'إغلاق القائمة' : 'فتح القائمة'}
            aria-expanded={menuOpen}
            aria-controls="admin-sidebar"
            onClick={() => setMenuOpen((o) => !o)}
          >
            <MenuIcon />
          </button>
          <div className="topbar-title">
            <h1>{page.title}</h1>
            {page.sub && <div className="sub">{page.sub}</div>}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div className="user-chip">
              <div className="avatar">{initial}</div> {username || 'فريق Eco Bel'}
              {role && <span className="role-tag">{ROLE_LABELS[role]}</span>}
            </div>
            <button className="logout-btn" onClick={logout}>تسجيل خروج</button>
          </div>
        </div>
        <div className="content">
          {isReadOnly(role) && !blocked && (
            <div
              role="note"
              style={{
                marginBottom: 16,
                padding: '10px 14px',
                borderRadius: 8,
                background: 'var(--color-primary-light)',
                color: 'var(--color-primary-ink)',
                fontSize: 13.5,
              }}
            >
              حسابك للعرض فقط — تقدر تشوف البيانات لكن مش تعدّلها.
            </div>
          )}
          <Suspense fallback={<div className="empty-state" role="status">جاري التحميل...</div>}>
            {blocked ? (
              <div className="empty-state">مفيش صفحات متاحة لحسابك. كلّم الإدارة عشان تفتحلك الصفحات.</div>
            ) : (
              <Outlet />
            )}
          </Suspense>
        </div>
      </main>
    </div>
  );
}

function MenuIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M4 6h16M4 12h16M4 18h16" />
    </svg>
  );
}
function DashboardIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="3" y="3" width="8" height="8" rx="2" /><rect x="13" y="3" width="8" height="8" rx="2" />
      <rect x="3" y="13" width="8" height="8" rx="2" /><rect x="13" y="13" width="8" height="8" rx="2" />
    </svg>
  );
}
function BoxIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M20 8 12 3 4 8v8l8 5 8-5V8Z" />
    </svg>
  );
}
function CartIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M3 3h2l2.4 12.2a2 2 0 0 0 2 1.8h7.6a2 2 0 0 0 2-1.6L21 5H6" />
    </svg>
  );
}
function GiftIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-6M12 2v13M8 11l4 4 4-4" />
    </svg>
  );
}
function MoneyIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="2" y="6" width="20" height="13" rx="2" /><path d="M2 10h20" />
    </svg>
  );
}
function TruckIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M3 6h11v10H3zM14 10h4l3 3v3h-7zM6 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM17 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z" />
    </svg>
  );
}
function TagIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="m20.59 13.41-7.17 7.17a2 2 0 0 1-2.83 0L3 13V3h10l7.59 7.59a2 2 0 0 1 0 2.82Z" />
      <circle cx="7.5" cy="7.5" r="1.5" fill="currentColor" stroke="none" />
    </svg>
  );
}
function UsersIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  );
}
function PlugIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M9 2v6M15 2v6M6 8h12v4a6 6 0 0 1-12 0V8zM12 18v4" />
    </svg>
  );
}
function ChartIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M3 3v18h18M8 17V10M13 17V6M18 17v-4" />
    </svg>
  );
}
function SparkleIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83" />
    </svg>
  );
}
function ReportIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6Z" />
      <path d="M14 2v6h6M9 13h6M9 17h6M9 9h1" />
    </svg>
  );
}
function StarIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2Z" />
    </svg>
  );
}
