import "@fontsource-variable/bricolage-grotesque";
import "@fontsource/atkinson-hyperlegible/400.css";
import "@fontsource/atkinson-hyperlegible/700.css";
import "./styles.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link, Navigate, RouterProvider } from "react-router-dom";

import { ApiError } from "./api";
import { Shell } from "./components/Shell";
import { SignIn, SignUp } from "./pages/Auth";
import { Team } from "./pages/Team";
import { NewTicket, TicketDetail } from "./pages/TicketDetail";
import { TicketsLayout } from "./pages/Tickets";
import { Platform, Usage } from "./pages/Usage";
import { RequireSignIn, ToastProvider } from "./session";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // A 4xx will not fix itself; only retry network and server errors.
      retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
});

function NotFound() {
  return (
    <main className="page" id="main">
      <h1>Page Not Found</h1>
      <p>
        <Link to="/tickets">Go to the Ticket Queue</Link>
      </p>
    </main>
  );
}

const router = createBrowserRouter([
  { path: "/sign-in", element: <SignIn /> },
  { path: "/sign-up", element: <SignUp /> },
  {
    element: (
      <RequireSignIn>
        <Shell />
      </RequireSignIn>
    ),
    children: [
      { index: true, element: <Navigate to="/tickets" replace /> },
      {
        path: "tickets",
        element: <TicketsLayout />,
        children: [
          { path: "new", element: <NewTicket /> },
          { path: ":id", element: <TicketDetail /> },
        ],
      },
      { path: "team", element: <Team /> },
      { path: "usage", element: <Usage /> },
      { path: "platform", element: <Platform /> },
    ],
  },
  { path: "*", element: <NotFound /> },
]);

const root = document.getElementById("root");
if (!root) throw new Error('index.html needs <div id="root">');

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
);
