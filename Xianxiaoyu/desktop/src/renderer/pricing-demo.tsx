import { createRoot } from 'react-dom/client';
import PricingPage from './pages/PricingPage';
import DealLab from './pages/DealLab';
import './index.css';
createRoot(document.getElementById('root')!).render(
  <main className="p-4 sm:p-8">
    {location.origin === 'http://127.0.0.1:18765' ? (
      <DealLab standalone />
    ) : (
      <PricingPage offline />
    )}
  </main>,
);
