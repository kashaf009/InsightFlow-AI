/** Destination for an agent card, routing signed-out visitors through signup. */
export function agentHref(agent: "analysis" | "blog", isSignedIn: boolean): string {
  const path = agent === "blog" ? "/blog" : "/chat";
  return isSignedIn ? path : `/signup?next=${encodeURIComponent(path)}`;
}
