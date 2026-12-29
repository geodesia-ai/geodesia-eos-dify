# Privacy
The plugin sends data only to the EOS address set by the administrator, and reads documents only from the Dify address set by the administrator. None of your data goes to third parties.

- **For each check:** the question, the passages found and the answer go to EOS.
- **For the graph:** with a Dify knowledge API key set, the plugin reads the full text of the documents of every knowledge base that key can open (in Dify: all those of the workspace) and copies it to EOS, which stores it. A document removed from Dify is marked as no longer in use in EOS; its text is not erased automatically. To erase it, use the erase function of EOS.
- **EOS status** also asks the public GitHub page of the releases if there is a newer version of the plugin. Nothing about you is in the request.
- **When EOS is switched off** in a node, that node sends nothing.
- **Results** are kept in the plugin storage of the Dify workspace for the number of days set in the credentials (30 by default), then deleted.
- **The pages have no password.** Anyone who can reach the endpoint address can read the panels and the graph, use the lab and the chat, and approve or reject proposals. Keep the address inside your network.
- **Keys** never reach the browser. The plugin keeps a copy of the credentials in its own storage in Dify, for its pages.
