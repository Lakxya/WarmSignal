import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ROLE_META, ROLES } from './data/constants'
import { WarmSignalProvider, useWarmSignal } from './context/WarmSignalContext'
import { AppShell } from './components/layout/AppShell'
import { LandingPage } from './pages/LandingPage'
import { LoginPage } from './pages/LoginPage'
import { RegisterPage } from './pages/RegisterPage'
import { ProfilePage } from './pages/ProfilePage'
import { RequestDetailPage } from './pages/RequestDetailPage'
import { DeliveryDetailPage } from './pages/DeliveryDetailPage'
import { RequesterDashboardPage } from './pages/requester/RequesterDashboardPage'
import { CreateRequestPage } from './pages/requester/CreateRequestPage'
import { RequesterHistoryPage } from './pages/requester/RequesterHistoryPage'
import { OrganisationDashboardPage } from './pages/organisation/OrganisationDashboardPage'
import { InventoryManagementPage } from './pages/organisation/InventoryManagementPage'
import { ProposalsQueuePage } from './pages/organisation/ProposalsQueuePage'
import { DispatchControlPage } from './pages/organisation/DispatchControlPage'
import { VolunteerDashboardPage } from './pages/volunteer/VolunteerDashboardPage'
import { VolunteerOffersPage } from './pages/volunteer/VolunteerOffersPage'
import { VolunteerHistoryPage } from './pages/volunteer/VolunteerHistoryPage'

function RequireAuth({ allowedRoles, children }) {
  const { currentUser } = useWarmSignal()

  if (!currentUser) {
    return <Navigate to="/login" replace />
  }

  if (allowedRoles && !allowedRoles.includes(currentUser.role)) {
    return <Navigate to={ROLE_META[currentUser.role].homePath} replace />
  }

  return children
}

export function AppRoutes() {
  return (
    <Routes>
      {/* Public pages */}
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      {/* Authenticated shell */}
      <Route
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        {/* Requester routes */}
        <Route
          path="/requester"
          element={
            <RequireAuth allowedRoles={[ROLES.REQUESTER]}>
              <RequesterDashboardPage />
            </RequireAuth>
          }
        />
        <Route
          path="/requester/new"
          element={
            <RequireAuth allowedRoles={[ROLES.REQUESTER]}>
              <CreateRequestPage />
            </RequireAuth>
          }
        />
        <Route
          path="/requester/requests"
          element={
            <RequireAuth allowedRoles={[ROLES.REQUESTER]}>
              <RequesterHistoryPage />
            </RequireAuth>
          }
        />

        {/* Organisation & Coordinator routes */}
        <Route
          path="/organisation"
          element={
            <RequireAuth allowedRoles={[ROLES.ORGANISATION]}>
              <OrganisationDashboardPage />
            </RequireAuth>
          }
        />
        <Route
          path="/organisation/inventory"
          element={
            <RequireAuth allowedRoles={[ROLES.ORGANISATION]}>
              <InventoryManagementPage />
            </RequireAuth>
          }
        />
        <Route
          path="/organisation/proposals"
          element={
            <RequireAuth allowedRoles={[ROLES.ORGANISATION]}>
              <ProposalsQueuePage />
            </RequireAuth>
          }
        />
        <Route
          path="/organisation/dispatch"
          element={
            <RequireAuth allowedRoles={[ROLES.ORGANISATION]}>
              <DispatchControlPage />
            </RequireAuth>
          }
        />

        {/* Volunteer routes */}
        <Route
          path="/volunteer"
          element={
            <RequireAuth allowedRoles={[ROLES.VOLUNTEER]}>
              <VolunteerDashboardPage />
            </RequireAuth>
          }
        />
        <Route
          path="/volunteer/offers"
          element={
            <RequireAuth allowedRoles={[ROLES.VOLUNTEER]}>
              <VolunteerOffersPage />
            </RequireAuth>
          }
        />
        <Route
          path="/volunteer/deliveries"
          element={
            <RequireAuth allowedRoles={[ROLES.VOLUNTEER]}>
              <VolunteerHistoryPage />
            </RequireAuth>
          }
        />

        {/* Shared authenticated detail & profile routes */}
        <Route path="/requests/:requestId" element={<RequestDetailPage />} />
        <Route path="/deliveries/:deliveryId" element={<DeliveryDetailPage />} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <WarmSignalProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </WarmSignalProvider>
  )
}
