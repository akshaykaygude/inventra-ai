import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import {
  type Admin,
  type Source,
  onExpired,
  setSession,
  signIn,
} from "../lib/api";

const client = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 0, refetchOnWindowFocus: false },
    mutations: { retry: 0 },
  },
});
interface Workspace {
  admin?: Admin;
  source: Source;
  setSource: (source: Source) => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}
const Session = createContext<Workspace | null>(null);
export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [admin, setAdmin] = useState<Admin>();
  const [source, setSource] = useState<Source>("operational");
  const logout = () => {
    setSession();
    void client.cancelQueries();
    client.clear();
    setAdmin(undefined);
    setSource("operational");
  };
  useEffect(() => {
    onExpired(logout);
    return () => onExpired(() => {});
  }, []);
  async function login(email: string, password: string) {
    client.clear();
    setAdmin(await signIn(email, password));
  }
  return (
    <QueryClientProvider client={client}>
      <Session.Provider value={{ admin, source, setSource, login, logout }}>
        {children}
      </Session.Provider>
    </QueryClientProvider>
  );
}
export function useWorkspace() {
  const session = useContext(Session);
  if (!session) throw new Error("Missing workspace context");
  return session;
}
