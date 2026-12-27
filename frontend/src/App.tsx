import { lazy } from 'react';
import { Navigate, Route, BrowserRouter, Routes } from 'react-router-dom';
import { ToastProvider } from './components/Toast';
import { AuthProvider, useAuth } from './context/AuthContext';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';

// Each page is its own chunk: the login screen and the first page load only
// what they use. Layout shows a loading state while a page's chunk arrives.
const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const ProductsPage = lazy(() => import('./pages/ProductsPage'));
const CategoriesPage = lazy(() => import('./pages/CategoriesPage'));
const B2BPage = lazy(() => import('./pages/B2BPage'));
const FreeDistributionPage = lazy(() => import('./pages/FreeDistributionPage'));
const FinancePage = lazy(() => import('./pages/FinancePage'));
const CouponsPage = lazy(() => import('./pages/CouponsPage'));
const OnlineOrdersPage = lazy(() => import('./pages/OnlineOrdersPage'));
const IntegrationsPage = lazy(() => import('./pages/IntegrationsPage'));
const SalesAnalyticsPage = lazy(() => import('./pages/SalesAnalyticsPage'));
const OffersPage = lazy(() => import('./pages/OffersPage'));
const RoutinesPage = lazy(() => import('./pages/RoutinesPage'));
const ShippingRatesPage = lazy(() => import('./pages/ShippingRatesPage'));
const ReportsPage = lazy(() => import('./pages/ReportsPage'));
const ReviewsPage = lazy(() => import('./pages/ReviewsPage'));
const MerchandisingPage = lazy(() => import('./pages/MerchandisingPage'));
const StaffPage = lazy(() => import('./pages/StaffPage'));

function RequireAuth({ children }: { children: React.ReactElement }) {
  const { isAuthenticated } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return children;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="products" element={<ProductsPage />} />
        <Route path="categories" element={<CategoriesPage />} />
        <Route path="b2b" element={<B2BPage />} />
        <Route path="free-distribution" element={<FreeDistributionPage />} />
        <Route path="finance" element={<FinancePage />} />
        <Route path="coupons" element={<CouponsPage />} />
        <Route path="online-orders" element={<OnlineOrdersPage />} />
        <Route path="sales-analytics" element={<SalesAnalyticsPage />} />
        <Route path="offers" element={<OffersPage />} />
        {/* The former Offer Builder lives inside the Offers page now. */}
        <Route path="promotions" element={<Navigate to="/offers" replace />} />
        <Route path="routines" element={<RoutinesPage />} />
        <Route path="shipping-rates" element={<ShippingRatesPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="reviews" element={<ReviewsPage />} />
        <Route path="merchandising" element={<MerchandisingPage />} />
        <Route path="settings/integrations" element={<IntegrationsPage />} />
        <Route path="settings/staff" element={<StaffPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  );
}
