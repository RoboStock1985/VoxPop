import '../index.css';

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { Gallery } from './Gallery';

// `?motion=reduce` forces reduced motion for viewing by hand (SPEC 18.11.1).
const params = new URLSearchParams(window.location.search);
if (params.get('motion') === 'reduce') document.documentElement.dataset['motion'] = 'reduce';

const rootElement = document.getElementById('root');
if (!rootElement) throw new Error('gallery.html is missing the #root element');

createRoot(rootElement).render(
  <StrictMode>
    <Gallery />
  </StrictMode>,
);
