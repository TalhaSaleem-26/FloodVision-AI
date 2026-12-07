import type { Models } from "../account/session";
import { session } from "../account/store";

let handoff: { workspace: string; account: string; generation: number; context: Models["CopilotContext"] } | undefined;

export function consumeContext(workspace: string, account: string) {
  const value = handoff?.workspace === workspace && handoff.account === account
    && handoff.generation === session.snapshot().generation ? handoff.context : undefined;
  return value ?? {};
}

export function clearContext() {
  handoff = undefined;
}

export function CopilotLink({ workspace, context, label }: {
  workspace: string; context: Models["CopilotContext"]; label: string;
}) {
  return <a href={`#/app/${workspace}/copilot`} onClick={(event) => {
    const snapshot = session.snapshot();
    const account = snapshot.user?.id;
    if (account && !(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)) {
      handoff = { workspace, account, generation: snapshot.generation, context };
    }
  }}>{label}</a>;
}
