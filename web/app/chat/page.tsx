import { SignedIn } from "../ui/signed-in";
import { Chat } from "./chat";

export default function ChatPage() {
  return (
    <SignedIn>
      <Chat />
    </SignedIn>
  );
}
