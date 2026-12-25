# Third-party integration notes

The original development workspace includes separate reference repositories. They are not bundled here. According to the project audit, the research/approval concepts from signal, Engine, Youtube-ai-story-agent, Local_AI_Factory and YT-agent were used as references, not copied source.

The external Cartoon Short Kit archive did not contain a standalone redistribution license. Its own README referenced mromidev/claude-animated-shorts (MIT) for the toon library, which is a separate upstream dependency. The kit itself is excluded. The local kit adapter expects users to supply an authorized copy. The setup script references pinned Three.js and toon.ts assets obtained separately; follow their upstream license terms.

The original dashboard used Lucide icon sprites. Both the sprites and corresponding license file have been excluded from this release, and the dashboard uses independent typographic symbols instead. The original development files are untouched.

Python dependencies, Ollama, FFmpeg, Playwright, model weights and other external tools have their own terms and are not redistributed here. No general license for the original project has been selected in this release.
