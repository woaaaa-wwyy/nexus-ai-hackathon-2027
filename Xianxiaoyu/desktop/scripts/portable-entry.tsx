import { createRoot } from 'react-dom/client';
import OfflineWorkbench from '../src/renderer/pages/OfflineWorkbench';
import '../src/renderer/index.css';
createRoot(document.getElementById('root')!).render(<OfflineWorkbench />);
