import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import '@fontsource-variable/geist'
import './styles.css'
import App from './App'
import { WorkspaceProvider } from './workspace'

const client = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 60_000, refetchOnWindowFocus: false } },
})
const root = document.getElementById('root')
if (!root) throw new Error('The dashboard root is missing.')

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <WorkspaceProvider><App /></WorkspaceProvider>
    </QueryClientProvider>
  </StrictMode>,
)
