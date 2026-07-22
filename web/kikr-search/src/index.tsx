import { List, ActionPanel, Action, showToast, Toast } from "@raycast/api";
import { useState, useEffect } from "react";
import fetch from "node-fetch";

// Target endpoint (configurable in Raycast settings, default to localhost)
const KIKR_API_URL = "http://127.0.0.1:8765";
const INTAKE_TOKEN = "aVDNi_Vx8zsLuWY9ItCF5QJvOMJRdtBPT89367FSKFw";

interface SearchResult {
  id: string;
  title: string;
  blurb: string;
  body: string;
  lane: string;
  workflow_state: string;
  search_score?: number;
}

export default function Command() {
  const [searchText, setSearchText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [results, setResults] = useState<SearchResult[]>([]);

  useEffect(() => {
    if (!searchText.trim()) {
      setResults([]);
      return;
    }

    const delayDebounce = setTimeout(() => {
      performSearch(searchText);
    }, 300);

    return () => clearTimeout(delayDebounce);
  }, [searchText]);

  async function performSearch(query: string) {
    setIsLoading(true);
    try {
      // Call local search endpoint
      const response = await fetch(
        `${KIKR_API_URL}/api/search?query=${encodeURIComponent(query)}&noded=true&limit=10`,
        {
          headers: {
            "Authorization": `Bearer ${INTAKE_TOKEN}`
          }
        }
      );

      if (!response.ok) {
        throw new Error(`HTTP Error ${response.status}`);
      }

      const data = (await response.json()) as { results?: SearchResult[] };
      setResults(data.results || []);
    } catch (err) {
      showToast({
        style: Toast.Style.Failure,
        title: "Kikr Search Failed",
        message: String(err)
      });
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <List
      isLoading={isLoading}
      onSearchTextChange={setSearchText}
      searchBarPlaceholder="Query Kikr ideas semantically..."
      throttle
    >
      <List.Section title="Results" subtitle={`${results.length} found`}>
        {results.map((item) => (
          <List.Item
            key={item.id}
            title={item.title}
            subtitle={item.lane || "unassigned"}
            accessories={[
              { text: item.workflow_state },
              { text: item.search_score ? `Match: ${item.search_score.toFixed(2)}` : "" }
            ]}
            actions={
              <ActionPanel>
                <Action.CopyToClipboard
                  title="Copy Note Content"
                  content={`# ${item.title}\n\n${item.body || item.blurb}`}
                />
                <Action.CopyToClipboard
                  title="Copy Title & Link"
                  content={`[${item.title}](${KIKR_API_URL}/notes/${item.id})`}
                />
              </ActionPanel>
            }
          />
        ))}
      </List.Section>
    </List>
  );
}
