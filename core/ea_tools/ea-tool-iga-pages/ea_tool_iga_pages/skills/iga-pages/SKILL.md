---
name: iga-pages
description: "IGA Pages CLI (iga) for Volcengine IGA: deploy and manage websites, full-stack apps, APIs and AI agents; Pages/Agents projects, builds, previews, logs, environment variables and integrations."
aliases:
  - iga
  - iga-pages-cli
  - iga-cli
  - volcengine-pages
when_to_use: "Deploy or manage sites, full-stack web apps, API services and AI agents on Volcengine IGA Pages/Agents using the iga CLI: link, dev, build, deploy, preview, inspect, logs, env and integrations."
metadata:
  requires:
    bins:
      - iga
  cliHelp: "iga --help"
---

# IGA Pages (iga)

Run `iga` commands through the `terminal` tool from the project root. Use `iga <command> --help` for the exact flags of the installed CLI. Choose the command group by project type:

- Websites, full-stack web apps and API services: `iga pages ...`
- AI agent applications (including projects using Agent or Blob SDKs): `iga agents ...`

A project is linked by `.iga/project.json` (`projectId` plus `appType: "agent"` for Agents; absent or `"pages"` for Pages). Use the same command group for `link`, `dev`, `build`, `deploy`, `list`, `preview`, `inspect`, `logs`, `env` and `integration`. Never commit `.iga/` or `.env.local`.

## Create, link and deploy

```shell
iga pages deploy --name my-app       # create on first use, then deploy to linked project
iga pages deploy                     # deploy existing linked project
iga pages link --project ID_OR_NAME  # link existing remote Pages project
iga pages dev                        # local dev, includes /api/* functions
iga pages build                      # local production build
```

Agents use the same flow with `iga agents`:

```shell
iga agents deploy --name my-agent
iga agents link --project ID_OR_NAME
iga agents link --name my-agent      # create without deploying
iga agents dev
iga agents build
```

Deployment inputs for Pages:

- `iga pages deploy` deploys project source (GitHub remote when authorized, otherwise upload).
- `iga pages deploy --prebuilt` uploads local `.iga/` build output from `iga pages build`; Pages upload projects only, not GitHub/Agent projects.
- A directory containing `index.html`/`index.htm` can deploy static assets directly from that directory.
- Share the full preview URL returned by deploy, including its access query parameters.

Keep `package.json` `scripts.dev` as the framework's own command (`next dev`, `vite`, etc.)—never point it at `iga pages dev` (recursive startup). Use `iga pages dev`/`iga agents dev` when API routes or server SDKs exist.

## Inspect, preview, logs and environment

```shell
iga pages list
iga pages preview
iga pages inspect
iga pages logs
iga pages env list --format=json
iga pages env add NAME --value VALUE --yes
iga pages env update NAME --value VALUE --yes
iga pages env remove NAME --yes
iga pages env pull
```

Replace `pages` with `agents` for Agent projects. `env` commands require a linked project; changes apply to the remote project on the next deployment. `env list` shows keys only; `env pull` writes local `.env.local` for development and is not required to deploy. Integration-managed variables are changed with `integration link`/`unlink`, not `env update`/`remove`. Pages supports Supabase and AI Gateway integrations; Agents support AI Gateway and not Supabase.

## Frameworks and build paths

| Project | Build path | Integration |
|---|---|---|
| Next.js | Built-in Next.js builder | None |
| Astro static | Static build | Optional adapter |
| Astro SSR/hybrid | Astro adapter | `@iga-pages/astro` required in `astro.config.*` |
| Nuxt full-stack | Nuxt module | `@iga-pages/nuxt` required in `nuxt.config.*` |
| Vite, Vue CLI, CRA, Angular, Hexo, Docusaurus, VitePress, VuePress | Static build | None |
| Plain HTML/JS/CSS | Static assets | None |

Astro versions supported: 5, 6, 7 (Astro 6/7 require Node >= 22.12; Astro 5 supports Node 20). Nuxt supported: `^3.17.7` and `^4.0.0`. Frameworks outside this matrix are unsupported—report that instead of attempting a generic static fallback. Confirm the adapter/module is both declared and enabled in framework config before deploying Astro SSR/hybrid or Nuxt full-stack.

## Safety and troubleshooting

- Confirm with the user before destructive actions (deleting projects or env variables, replacing an existing linked project).
- Do not print secrets from `.env.local` or environment variable values.
- If deploy fails, inspect that deployment's build and runtime logs with `iga pages logs`; for startup failures query without `--level error` first.
- Never switch project types silently; a directory linked to one app type must keep using that command group.

## References

- Official CLI guide: <https://docs.volcengine.com/docs/station-wide-acceleration/iga-pages-cli-guide?lang=zh>
- Official CLI manual: <https://docs.volcengine.com/docs/Station-wideacceleration/IGAPagesCLIUserManual?lang=zh>
- Official skill: <https://github.com/volc-iga-pages/iga-pages-skills>
