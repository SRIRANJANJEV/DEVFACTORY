import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Discovery from "./pages/Discovery";
import Evidence from "./pages/Evidence";
import Factory from "./pages/Factory";
import Harbor from "./pages/Harbor";
import History from "./pages/History";
import Intelligence from "./pages/Intelligence";
import NewRun from "./pages/NewRun";
import Onboarding from "./pages/Onboarding";
import Overview from "./pages/Overview";
import Repositories from "./pages/Repositories";
import Settings from "./pages/Settings";
import TaskProof from "./pages/TaskProof";

export default function App() {
  return (
    <Routes>
      <Route path="/onboarding" element={<Onboarding />} />
      <Route path="/*" element={
        <Layout>
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/new" element={<NewRun />} />
            <Route path="/repositories" element={<Repositories />} />
            <Route path="/intelligence" element={<Intelligence />} />
            <Route path="/discovery" element={<Discovery />} />
            <Route path="/factory" element={<Factory />} />
            <Route path="/taskproof" element={<TaskProof />} />
            <Route path="/harbor" element={<Harbor />} />
            <Route path="/evidence" element={<Evidence />} />
            <Route path="/history" element={<History />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<Overview />} />
          </Routes>
        </Layout>
      } />
    </Routes>
  );
}
