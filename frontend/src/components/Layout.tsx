import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../lib/auth';

type NavItem = { to: string; label: string; end?: boolean };
type NavSection = { heading?: string; items: NavItem[] };

const sections: NavSection[] = [
  {
    items: [{ to: '/', label: 'Dashboard', end: true }],
  },
  {
    heading: 'Herd Management',
    items: [
      { to: '/animals', label: 'Animals' },
      { to: '/sales', label: 'Sold' },
      { to: '/deaths', label: 'Deaths' },
      { to: '/breeding', label: 'Breeding' },
    ],
  },
  {
    heading: 'Maternity',
    items: [
      { to: '/births', label: 'Births' },
    ],
  },
  {
    heading: 'Heifers Management',
    items: [
      { to: '/heifers', label: 'Heifers' },
    ],
  },
  {
    heading: 'Production',
    items: [
      { to: '/milkings', label: 'Milk Production' },
    ],
  },
  {
    heading: 'Document Management',
    items: [
      { to: '/documents', label: 'Documents' },
      { to: '/to-be-matched', label: 'To Be Matched' },
      { to: '/pending-approval', label: 'Pending Approval' },
      { to: '/payment-due', label: 'Payment Due' },
      { to: '/event-log', label: 'Event Log' },
      { to: '/document-types', label: 'Document Types' },
    ],
  },
  {
    heading: 'Vendor Management',
    items: [
      { to: '/vendors', label: 'Vendors' },
    ],
  },
  {
    heading: 'Inventory Management',
    items: [
      { to: '/inventory', label: 'Inventory' },
    ],
  },
  {
    heading: 'Feed Management',
    items: [
      { to: '/feed', label: 'Feed' },
    ],
  },
  {
    heading: 'Dairy Maintenance',
    items: [
      { to: '/maintenance/parlor', label: 'Dairy Parlor' },
      { to: '/maintenance/equipment', label: 'Dairy Equipment' },
    ],
  },
  {
    heading: 'Operations',
    items: [
      { to: '/purchases', label: 'Purchases' },
      { to: '/import-jobs', label: 'Import Jobs' },
    ],
  },
];

export default function Layout() {
  const { user, logout } = useAuth();
  return (
    <div className="min-h-screen bg-gray-50 flex">
      <aside className="w-60 bg-brand-800 text-white flex flex-col">
        <div className="p-4 border-b border-brand-700">
          <h1 className="text-lg font-bold">🐄 Dairy Farm</h1>
          <p className="text-xs text-brand-100 mt-0.5">Tracking System</p>
        </div>
        <nav className="flex-1 p-2 overflow-y-auto">
          {sections.map((section, sIdx) => (
            <div key={sIdx} className={sIdx > 0 ? 'mt-4' : ''}>
              {section.heading && (
                <div className="px-3 pb-1 text-[10px] uppercase tracking-wider text-brand-200/80 font-semibold">
                  {section.heading}
                </div>
              )}
              <div className="space-y-1">
                {section.items.map((n) => (
                  <NavLink
                    key={n.to}
                    to={n.to}
                    end={n.end}
                    className={({ isActive }) =>
                      `block px-3 py-2 rounded text-sm ${
                        isActive ? 'bg-brand-600' : 'hover:bg-brand-700'
                      }`
                    }
                  >
                    {n.label}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
        <div className="p-3 border-t border-brand-700 text-xs">
          <div className="font-medium">{user?.full_name}</div>
          <div className="text-brand-100 capitalize">{user?.role}</div>
          <button onClick={logout} className="mt-2 text-brand-100 hover:text-white underline">
            Sign out
          </button>
        </div>
      </aside>
      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
