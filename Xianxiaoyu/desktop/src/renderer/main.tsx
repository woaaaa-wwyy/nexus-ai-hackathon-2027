import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import OfflineWorkbench from './pages/OfflineWorkbench';
import './index.css';

const container = document.getElementById('root');
if (container) {
  createRoot(container).render(
    <StrictMode>
      {location.protocol === 'app:' && location.hostname === 'demo' ? (
        <OfflineWorkbench />
      ) : (
        <App />
      )}
    </StrictMode>,
  );
}
