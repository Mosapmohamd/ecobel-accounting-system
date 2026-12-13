import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import {
  reportsApi,
  productsApi,
  onlineOrdersApi,
  type DashboardSummary,
  type DashboardPeriod,
  type MonthlySalesPoint,
  type OnlineOrder,
  type OnlineOrderStatus,
  type Product,
} from '../lib/api';

/** Same words as the online orders page. */
const orderStatusLabel: Record<OnlineOrderStatus, string> = {
  pending: 'قيد التجهيز',
  shipped: 'في الطريق',
  delivered: 'تم التوصيل',
  cancelled: 'ملغي',
};
const orderStatusNote: Record<OnlineOrderStatus, string> = {
  pending: 'محتاجة تجهيز وشحن',
  shipped: 'في الطريق للعميلة',
  delivered: 'اتسلّمت واتحصّلت',
  cancelled: 'الكميات رجعت للمخزون',
};
const orderStatuses: OnlineOrderStatus[] = ['pending', 'shipped', 'delivered', 'cancelled'];
const RECENT_ORDERS = 6;

function money(n: number) {
  return n.toLocaleString('ar-EG', { maximumFractionDigits: 0 }) + ' ج.م';
}

const periods: { value: DashboardPeriod; label: string }[] = [
  { value: 'today', label: 'اليوم' },
  { value: 'month', label: 'الشهر' },
  { value: 'quarter', label: 'الربع' },
  { value: 'year', label: 'السنة' },
];

export default function DashboardPage() {
  const [period, setPeriod] = useState<DashboardPeriod>('today');
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [monthly, setMonthly] = useState<MonthlySalesPoint[]>([]);
  const [lowStock, setLowStock] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // Site orders: their own request, so a failure never hides the rest of the dashboard.
  const [orders, setOrders] = useState<OnlineOrder[] | null>(null);
  const [ordersError, setOrdersError] = useState(false);

  useEffect(() => {
    onlineOrdersApi
      .list()
      .then(setOrders)
      .catch(() => setOrdersError(true));
  }, []);

  useEffect(() => {
    setLoading(true);
    Promise.all([reportsApi.dashboard(period), reportsApi.monthlySales(6), productsApi.list({ low_stock_only: true })])
      .then(([s, m, p]) => {
        setSummary(s);
        setMonthly(m);
        setLowStock(p);
      })
      .catch(() => setError('تعذر تحميل بيانات الداشبورد'))
      .finally(() => setLoading(false));
  }, [period]);

  const countOf = (s: OnlineOrderStatus) => (orders ?? []).filter((o) => o.status === s).length;
  const recent = [...(orders ?? [])]
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
    .slice(0, RECENT_ORDERS);

  return (
    <div>
      {/* Orders first: what needs doing today, before the money figures. */}
      <div className="panel">
        <div className="panel-head">
          <h2>طلبات الموقع حسب الحالة</h2>
          {orders && countOf('pending') > 0 && (
            <span className="order-status pending">{countOf('pending').toLocaleString('ar-EG')} طلب محتاج تجهيز</span>
          )}
          <Link to="/online-orders" style={{ fontSize: 13, fontWeight: 700, color: 'var(--color-primary-ink)', textDecoration: 'none' }}>
            كل الطلبات ←
          </Link>
        </div>
        {ordersError ? (
          <div className="error-banner" style={{ margin: 22 }}>تعذر تحميل طلبات الموقع</div>
        ) : !orders ? (
          <div className="empty-state">جاري تحميل الطلبات...</div>
        ) : (
          <>
            <div className="pipeline">
              {orderStatuses.map((s) => (
                <Link key={s} to={`/online-orders?status=${s}`} className={`pipe-card ${s}`}>
                  <span className={`order-status ${s}`} style={{ alignSelf: 'flex-start' }}>{orderStatusLabel[s]}</span>
                  <span className="pipe-count">{countOf(s).toLocaleString('ar-EG')}</span>
                  <span className="pipe-note">{orderStatusNote[s]}</span>
                </Link>
              ))}
            </div>
            {recent.length === 0 ? (
              <div className="empty-state">لسه مفيش طلبات على الموقع.</div>
            ) : (
              <div style={{ overflowX: 'auto', borderTop: '1px solid var(--color-line)' }}>
                <table>
                  <thead>
                    <tr>
                      <th>الطلب</th>
                      <th>العميلة</th>
                      <th>الإجمالي</th>
                      <th>الحالة</th>
                      <th>التاريخ</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recent.map((o) => (
                      <tr key={o.id}>
                        <td style={{ fontWeight: 700 }}>
                          <Link to={`/online-orders?status=${o.status}`} style={{ color: 'var(--color-primary-ink)', textDecoration: 'none' }} dir="ltr">
                            #{o.order_number}
                          </Link>
                        </td>
                        <td>
                          {o.customer_name}
                          <div style={{ fontSize: 12, color: 'var(--color-ink-muted)' }}>
                            {o.items.reduce((n, it) => n + it.quantity, 0).toLocaleString('ar-EG')} قطعة
                          </div>
                        </td>
                        <td style={{ fontWeight: 700 }}>{money(o.total_amount)}</td>
                        <td><span className={`order-status ${o.status}`}>{orderStatusLabel[o.status]}</span></td>
                        <td style={{ color: 'var(--color-ink-muted)' }}>{new Date(o.created_at).toLocaleDateString('ar-EG', { day: 'numeric', month: 'short' })}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 18 }}>
        <h2 style={{ fontFamily: 'var(--font-body)', fontSize: 16, fontWeight: 700 }}>الأرقام {periodNoun(period) === 'اليوم' ? 'النهارده' : `خلال ${periodNoun(period)}`}</h2>
        <div className="segmented" role="group" aria-label="الفترة">
          {periods.map((p) => (
            <button key={p.value} type="button" aria-pressed={period === p.value} onClick={() => setPeriod(p.value)}>
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}

      {loading || !summary ? (
        <div className="empty-state">جاري التحميل...</div>
      ) : (
        <>
          <div className="kpi-grid">
            <div className="kpi-card" title="طلبات الموقع اللي اتسلّمت واتحصّلت (دفع عند الاستلام) بس — اللي لسه ما اتسلّمتش أو اتلغت، وأوردرات الجملة، مش محسوبة">
              <div className="label">إيراد المبيعات {periodNoun(period)}</div>
              <div className="value">{money(summary.period_revenue)}</div>
              <div style={{ fontSize: 12, color: 'var(--color-ink-muted)', marginTop: 4 }}>
                طلبات الموقع المكتملة والمدفوعة
                {summary.period_returns > 0 && <> · بعد خصم مرتجعات {money(summary.period_returns)}</>}
                {summary.period_other_income > 0 && <> · إيرادات أخرى {money(summary.period_other_income)}</>}
              </div>
            </div>
            <div className="kpi-card">
              <div className="label">مصروفات {periodNoun(period)}</div>
              <div className="value">{money(summary.period_expense)}</div>
            </div>
            <div className="kpi-card" title="مبيعات الجملة المسجّلة — مش محسوبة في الإيراد لحد ما يبقى للأوردرات حالة تسليم ودفع">
              <div className="label">مبيعات الجملة B2B (خارج الإيراد)</div>
              <div className="value" style={{ color: 'var(--color-success-strong)' }}>{money(summary.period_b2b_sales)}</div>
            </div>
            <div className="kpi-card">
              <div className="label">منتجات محتاجة انتباه</div>
              <div className="value">{summary.low_stock_count + summary.out_of_stock_count}</div>
            </div>
          </div>

          <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(3, 1fr)' }}>
            <div className="kpi-card">
              <div className="label">عدد المنتجات النشطة</div>
              <div className="value">{summary.total_products}</div>
            </div>
            <div className="kpi-card">
              <div className="label">عمليات توزيع مجاني {periodNoun(period)}</div>
              <div className="value">{summary.free_distribution_events}</div>
            </div>
            <div className="kpi-card">
              <div className="label">قطع موزَّعة مجانًا {periodNoun(period)}</div>
              <div className="value" style={{ color: 'var(--color-error)' }}>{summary.free_distribution_pieces}</div>
            </div>
          </div>

          <div className="panel">
            <div className="panel-head">
              <h2>المبيعات — آخر 6 شهور</h2>
            </div>
            {monthly.length > 0 && monthly.every((m) => m.total === 0) ? (
              <div className="empty-state">مفيش مبيعات من الموقع في آخر 6 شهور لسه — بتظهر هنا أول ما طلب يتسلّم ويتدفع.</div>
            ) : (
            <div className="panel-body" style={{ height: 260 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={monthly}>
                  <XAxis dataKey="month" tickFormatter={arabicMonth} stroke="var(--color-ink-muted)" fontSize={12} />
                  <YAxis stroke="var(--color-ink-muted)" fontSize={12} />
                  <Tooltip formatter={(v) => money(Number(v))} labelFormatter={(m) => arabicMonth(String(m))} />
                  <Bar dataKey="total" fill="var(--color-chart-1)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            )}
          </div>

          <div className="panel">
            <div className="panel-head">
              <h2>منتجات محتاجة إعادة طلب</h2>
            </div>
            {lowStock.length === 0 ? (
              <div className="empty-state">مفيش منتجات قاربت على النفاد دلوقتي.</div>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>المنتج</th>
                    <th>الكمية المتاحة</th>
                    <th>الحالة</th>
                  </tr>
                </thead>
                <tbody>
                  {lowStock.map((p) => (
                    <tr key={p.id}>
                      <td style={{ fontWeight: 600 }}>{p.name}</td>
                      <td>{p.quantity}</td>
                      <td>
                        <span className={`status ${p.stock_status}`}>
                          {p.stock_status === 'out' ? 'نفذ' : 'منخفض'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function periodNoun(p: DashboardPeriod) {
  return { today: 'اليوم', month: 'الشهر', quarter: 'الربع', year: 'السنة' }[p];
}

// The API labels months with English abbreviations (Jan…Dec).
const ARABIC_MONTHS: Record<string, string> = {
  Jan: 'يناير', Feb: 'فبراير', Mar: 'مارس', Apr: 'أبريل', May: 'مايو', Jun: 'يونيو',
  Jul: 'يوليو', Aug: 'أغسطس', Sep: 'سبتمبر', Oct: 'أكتوبر', Nov: 'نوفمبر', Dec: 'ديسمبر',
};

function arabicMonth(m: string): string {
  return ARABIC_MONTHS[m] ?? m;
}
