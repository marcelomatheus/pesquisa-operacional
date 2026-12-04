import React from 'react'
import ReactDOM from 'react-dom/client'
import { HashRouter } from 'react-router-dom'
import '@fontsource-variable/ibm-plex-sans/wght.css'
import '@fontsource/ibm-plex-mono/400.css'
import '@fontsource/ibm-plex-mono/500.css'
import App from './App'
import { AuthProvider } from './auth/AuthProvider'
import './styles.css'
import './styles-v2.css'
import './styles-pr4.css'
import './styles-pr5.css'
import './styles-pr6.css'
import './styles-pr7.css'
import './styles-auth.css'
import './styles-cloud.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <HashRouter>
      <AuthProvider><App /></AuthProvider>
    </HashRouter>
  </React.StrictMode>,
)

import './styles-geometry-3d.css'
