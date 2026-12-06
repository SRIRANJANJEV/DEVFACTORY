import { useEffect } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useProviders } from "./components/Providers";

export default function AppGuard({ children }: { children: React.ReactNode }) {
  const navigate = useNavigate();
  const location = useLocation();
  const providers = useProviders();

  useEffect(() => {
    // Skip onboarding check if already on onboarding page
    if (location.pathname === "/onboarding") return;

    // If providers data is loaded and no provider is configured, redirect to onboarding
    if (providers.data && !providers.data.anthropic.configured && !providers.data.ollama.reachable) {
      navigate("/onboarding", { replace: true });
    }
  }, [providers.data, location.pathname, navigate]);

  // If on onboarding page, just render children (the onboarding component handles its own logic)
  if (location.pathname === "/onboarding") {
    return <>{children}</>;
  }

  // If providers not loaded yet or a provider is configured, render children
  return <>{children}</>;
}
