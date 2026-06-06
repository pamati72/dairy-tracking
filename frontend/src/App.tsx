import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from './lib/auth';
import Layout from './components/Layout';
import LoginPage from './pages/Login';
import Dashboard from './pages/Dashboard';
import AnimalsPage from './pages/Animals';
import AnimalDetail from './pages/AnimalDetail';
import BirthsPage from './pages/Births';
import DeathsPage from './pages/Deaths';
import TransactionsPage from './pages/Transactions';
import MilkingsPage from './pages/Milkings';
import InventoryPage from './pages/Inventory';
import ImportJobsPage from './pages/ImportJobs';
import VendorsPage from './pages/Vendors';
import DocumentTypesPage from './pages/DocumentTypes';
import DocumentsPage from './pages/Documents';
import DocumentDetail from './pages/DocumentDetail';
import ToBeMatchedPage from './pages/ToBeMatched';
import PendingApprovalPage from './pages/PendingApproval';
import PaymentDuePage from './pages/PaymentDue';
import EventLogPage from './pages/EventLog';
import ComingSoon from './pages/ComingSoon';

function Protected({ children }: { children: JSX.Element }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="p-8 text-gray-500">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="animals" element={<AnimalsPage />} />
        <Route path="animals/:id" element={<AnimalDetail />} />
        <Route path="births" element={<BirthsPage />} />
        <Route path="deaths" element={<DeathsPage />} />
        <Route path="sales" element={<TransactionsPage lockedDirection="sale" />} />
        <Route path="purchases" element={<TransactionsPage lockedDirection="purchase" />} />
        {/* Back-compat: existing bookmarks and OCR-scan links to /transactions land on Sales. */}
        <Route path="transactions" element={<Navigate to="/sales" replace />} />
        <Route path="milkings" element={<MilkingsPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="import-jobs" element={<ImportJobsPage />} />
        <Route path="vendors" element={<VendorsPage />} />
        <Route path="document-types" element={<DocumentTypesPage />} />
        <Route path="documents" element={<DocumentsPage />} />
        <Route path="documents/:id" element={<DocumentDetail />} />
        <Route path="to-be-matched" element={<ToBeMatchedPage />} />
        <Route path="pending-approval" element={<PendingApprovalPage />} />
        <Route path="payment-due" element={<PaymentDuePage />} />
        <Route path="event-log" element={<EventLogPage />} />

        {/* Placeholder routes — the sidebar groups are visible but the underlying
            features are on the roadmap. These render a uniform "Coming soon" page. */}
        <Route path="breeding" element={
          <ComingSoon title="Breeding"
            description="Track AI events, pregnancy checks, and breeding history." />
        } />
        <Route path="heifers" element={
          <ComingSoon title="Heifers"
            description="Manage replacement heifers from birth through first calving." />
        } />
        <Route path="feed" element={
          <ComingSoon title="Feed"
            description="Ration formulation, feed inventory, and consumption tracking." />
        } />
        <Route path="maintenance/parlor" element={
          <ComingSoon title="Dairy Parlor"
            description="Parlor cleaning schedules, CIP cycles, and service logs." />
        } />
        <Route path="maintenance/equipment" element={
          <ComingSoon title="Dairy Equipment"
            description="Equipment register, preventive maintenance, and repair history." />
        } />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
