import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useProviders } from "../components/Providers";
import { Badge, Button, Card, ErrorBox, Field, inputCls, Page } from "../components/ui";

type Provider = {
  id: string;
  name: string;
  description: string;
  needsKey: boolean;
  popularModels: string[];
  docsUrl: string;
};

const PROVIDERS: Provider[] = [
  {
    id: "anthropic",
    name: "Anthropic Claude",
    description: "State-of-the-art reasoning and coding with strong safety. Best for complex tasks.",
    needsKey: true,
    popularModels: ["claude-opus-5-5", "claude-sonnet-4-5", "claude-haiku-4-5"],
    docsUrl: "https://docs.anthropic.com",
  },
  {
    id: "openai",
    name: "OpenAI",
    description: "GPT-4 and GPT-4o models with excellent coding capabilities.",
    needsKey: true,
    popularModels: ["gpt-4o", "gpt-4-turbo", "gpt-4"],
    docsUrl: "https://platform.openai.com/docs",
  },
  {
    id: "google",
    name: "Google Gemini",
    description: "Multimodal AI with strong reasoning and coding support.",
    needsKey: true,
    popularModels: ["gemini-2.5-pro", "gemini-2.0-flash", "gemini-1.5-pro"],
    docsUrl: "https://ai.google.dev/docs",
  },
  {
    id: "azure",
    name: "Azure OpenAI",
    description: "Enterprise-grade OpenAI models with Azure security and compliance.",
    needsKey: true,
    popularModels: ["gpt-4o", "gpt-4-turbo", "gpt-35-turbo"],
    docsUrl: "https://learn.microsoft.com/azure/ai-services/openai",
  },
  {
    id: "aws",
    name: "AWS Bedrock",
    description: "Managed AI service with multiple model choices (Claude, Titan, Llama).",
    needsKey: true,
    popularModels: ["anthropic.claude-3-5-sonnet", "anthropic.claude-3-opus", "meta.llama3-70b"],
    docsUrl: "https://docs.aws.amazon.com/bedrock",
  },
  {
    id: "cohere",
    name: "Cohere",
    description: "Specialized in text generation and understanding with RAG capabilities.",
    needsKey: true,
    popularModels: ["command-r-plus", "command-r", "command"],
    docsUrl: "https://docs.cohere.com",
  },
  {
    id: "mistral",
    name: "Mistral AI",
    description: "Open-weight models with strong performance and efficient pricing.",
    needsKey: true,
    popularModels: ["mistral-large", "mixtral-8x7b", "mistral-medium"],
    docsUrl: "https://docs.mistral.ai",
  },
  {
    id: "huggingface",
    name: "Hugging Face",
    description: "Access to thousands of open models via Inference API.",
    needsKey: true,
    popularModels: ["meta-llama/Llama-3.1-70B", "mistralai/Mistral-7B", "Qwen/Qwen2.5-72B"],
    docsUrl: "https://huggingface.co/docs/api-inference",
  },
  {
    id: "replicate",
    name: "Replicate",
    description: "Run open-source models with a simple API.",
    needsKey: true,
    popularModels: ["meta/llama-3.1-70b", "mistralai/mistral-large", "deepseek-ai/deepseek-coder"],
    docsUrl: "https://replicate.com/docs",
  },
  {
    id: "together",
    name: "Together AI",
    description: "Fast, affordable inference on open-source models.",
    needsKey: true,
    popularModels: ["meta-llama/Llama-3.1-70B-Instruct", "mistralai/Mixtral-8x7B-Instruct"],
    docsUrl: "https://docs.together.ai",
  },
  {
    id: "perplexity",
    name: "Perplexity AI",
    description: "Search-augmented LLM with real-time web access.",
    needsKey: true,
    popularModels: ["llama-3.1-sonar-large-128k", "llama-3.1-sonar-small-128k"],
    docsUrl: "https://docs.perplexity.ai",
  },
  {
    id: "groq",
    name: "Groq",
    description: "Ultra-fast inference with proprietary LPU technology.",
    needsKey: true,
    popularModels: ["llama-3.1-70b-versatile", "mixtral-8x7b-32768", "gemma-7b-it"],
    docsUrl: "https://groq.com/docs",
  },
  {
    id: "deepseek",
    name: "DeepSeek",
    description: "Open-source coding models with excellent performance.",
    needsKey: true,
    popularModels: ["deepseek-coder", "deepseek-chat"],
    docsUrl: "https://platform.deepseek.com",
  },
  {
    id: "xai",
    name: "xAI (Grok)",
    description: "xAI's Grok models with real-time knowledge access.",
    needsKey: true,
    popularModels: ["grok-2", "grok-1"],
    docsUrl: "https://docs.x.ai",
  },
  {
    id: "fireworks",
    name: "Fireworks.ai",
    description: "Fast inference on open-source models with competitive pricing.",
    needsKey: true,
    popularModels: ["llama-v3p1-70b-instruct", "mixtral-8x7b-instruct"],
    docsUrl: "https://fireworks.ai/docs",
  },
  {
    id: "ollama",
    name: "Ollama (Local)",
    description: "Run models locally on your machine. No API key needed, but requires GPU/CPU resources.",
    needsKey: false,
    popularModels: ["qwen2.5-coder:14b", "llama3.1:8b", "deepseek-coder:6.7b"],
    docsUrl: "https://ollama.com",
  },
];

export default function Onboarding() {
  const navigate = useNavigate();
  const providers = useProviders();
  const [selectedProvider, setSelectedProvider] = useState<string | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  // Check if any provider is already configured
  const isConfigured = providers.data?.anthropic.configured || providers.data?.ollama.reachable;

  // Skip onboarding if already configured and user navigated here manually
  useEffect(() => {
    if (isConfigured && !selectedProvider) {
      navigate("/", { replace: true });
    }
  }, [isConfigured, selectedProvider, navigate]);

  const handleSelectProvider = (providerId: string) => {
    setSelectedProvider(providerId);
    setErr(null);
    setMsg(null);
  };

  const handleBack = () => {
    setSelectedProvider(null);
    setApiKey("");
    setErr(null);
    setMsg(null);
  };

  const handleSave = async () => {
    if (!selectedProvider) return;

    setBusy(true);
    setErr(null);
    setMsg(null);

    try {
      if (selectedProvider === "ollama") {
        // For Ollama, just reload providers to check if it's reachable
        await providers.reload();
        if (providers.data?.ollama.reachable) {
          setMsg("Ollama detected successfully!");
          setTimeout(() => navigate("/"), 1500);
        } else {
          setErr("Ollama is not running. Please start it with 'ollama serve' and try again.");
        }
      } else {
        // For API providers, save the key
        await api.post("/api/system/api-key", { provider: selectedProvider, api_key: apiKey });
        setMsg("API key saved successfully!");
        setTimeout(() => navigate("/"), 1500);
      }
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const provider = PROVIDERS.find((p) => p.id === selectedProvider);

  return (
    <Page title="Welcome to DEVFACTORY" subtitle="Connect an LLM provider to get started with automated task generation and validation.">
      {!selectedProvider ? (
        <div className="max-w-4xl">
          <div className="mb-6 text-sm text-ink-300">
            Choose a provider to connect. You can change this later in Settings.
          </div>
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {PROVIDERS.map((p) => (
              <div
                key={p.id}
                onClick={() => handleSelectProvider(p.id)}
                className="cursor-pointer hover:border-brand-400/50 transition-colors"
              >
                <Card
                  title={p.name}
                  right={
                    providers.data?.anthropic.configured && p.id === "anthropic" ? (
                      <Badge tone="ok">configured</Badge>
                    ) : providers.data?.ollama.reachable && p.id === "ollama" ? (
                      <Badge tone="ok">running</Badge>
                    ) : null
                  }
                >
                  <div className="space-y-2">
                    <p className="text-sm text-ink-300">{p.description}</p>
                    <div className="text-xs text-ink-400">
                      {p.needsKey ? "Requires API key" : "No API key needed (local)"}
                    </div>
                    <div className="text-xs text-ink-400">
                      Popular: {p.popularModels.slice(0, 2).join(", ")}
                    </div>
                  </div>
                </Card>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="max-w-2xl">
          <div className="mb-4">
            <Button kind="secondary" onClick={handleBack}>
              ← Back to providers
            </Button>
          </div>
          <Card title={`Connect ${provider?.name}`}>
            <div className="space-y-4">
              <p className="text-sm text-ink-300">{provider?.description}</p>

              {provider?.needsKey ? (
                <>
                  <Field
                    label="API Key"
                    hint={`Your ${provider?.name} API key. This will be stored securely in the server's .env file and never shown again.`}
                  >
                    <input
                      type="password"
                      autoComplete="off"
                      className={inputCls}
                      placeholder={`Enter your ${provider?.name} API key`}
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                    />
                  </Field>
                  <div className="text-xs text-ink-400">
                    Don't have an API key?{" "}
                    <a
                      href={provider?.docsUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-brand-400 hover:underline"
                    >
                      Get one from {provider?.name}
                    </a>
                  </div>
                </>
              ) : (
                <div className="space-y-3">
                  <p className="text-sm text-ink-300">
                    Ollama runs models locally on your machine. Make sure you have it installed and running:
                  </p>
                  <div className="bg-ink-900 p-3 rounded text-xs font-mono">
                    <div>1. Install from ollama.com</div>
                    <div>2. Run: ollama serve</div>
                    <div>3. Pull a model: ollama pull qwen2.5-coder:14b</div>
                  </div>
                  <div className="text-xs text-ink-400">
                    <a
                      href={provider?.docsUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-brand-400 hover:underline"
                    >
                      Learn more about Ollama
                    </a>
                  </div>
                </div>
              )}

              <div className="flex gap-2 pt-2">
                <Button
                  kind="primary"
                  disabled={busy || (provider?.needsKey && apiKey.trim().length < 10)}
                  onClick={handleSave}
                >
                  {busy ? "Connecting..." : provider?.needsKey ? "Save API Key" : "Check Connection"}
                </Button>
              </div>

              {msg && <div className="text-sm text-ok-400">{msg}</div>}
              <ErrorBox error={err} />
            </div>
          </Card>
        </div>
      )}
    </Page>
  );
}
