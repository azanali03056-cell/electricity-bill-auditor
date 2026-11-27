# Security and privacy baseline

- Private object storage; no public bill URLs.
- Enforce per-user ownership for every audit and file read/write.
- Keep API keys/service credentials server-side and out of Git.
- Validate upload content, size, pages, parsing, and filenames.
- Do not log raw bills or personal identifiers.
- Use redacted authorized evaluation samples.
- Define retention and deletion before public release.
- Apply rate limits and safe failure behavior.
- Review dependencies and deployment permissions before release.
