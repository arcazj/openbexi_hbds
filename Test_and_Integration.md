# HBDS Graphic Simulator Test And Integration Guide

This guide describes end-to-end testing for the HBDS Graphic Simulator, from first setup through deep UI, API, server, collaboration, and release validation.

The examples use Windows PowerShell because the current development environment is Windows. Equivalent commands can be run from other shells with the same Python and Node.js tools.

The repeatable release qualification entry point is now
`py -B tests_and_integration/scripts/run.py --profile full`.
Read [the qualification guide](tests_and_integration/README.md) for prerequisites,
quick/full/release profiles, isolated runs, reports and native package gates.
[The executable coverage matrix](tests_and_integration/qualification_matrix.md)
maps requirements to tests, including all functors and deep three-user collaboration.
The manual scenarios below remain useful for exploratory acceptance.

## 1. Test Scope

Use this guide to validate:

* static browser mode
* connected Python server mode
* Models, Edit, Tests, and Help views
* `HBDS/structures_manifest.json` and the unchanged `test_models/` manifest
* model and test model metadata consistency and unique IDs
* model load, edit, save, backup, and reload
* 2-D and 3-D rendering
* zoom, pan, fit, and overview behavior
* class, hyperclass, attribute, and link editing
* AI Support configuration UI for HBDS model generation, validation, and improvement prompts
* model tree sidebar search, selection, and multi-selection
* duplicate, copy, and paste for selected class and hyperclass nodes
* bulk attribute add and selected attribute reorder
* link source/target swap and route presets
* selected subgraph export
* layout algorithms
* API documentation and OpenAPI output
* server connection indicator
* shell menu app version display
* collaboration panel and conflict-resolution choices
* immediate class, hyperclass, and attribute label rendering after model load
* smoke tests, manifest validation, naming lint, AI helper tests, productivity helper tests, and browser collaboration regression

## 2. Investigation Issue Ledger

This section records the regression issues that must stay covered by future test passes.

Resolved or mitigated issues:

* Class, hyperclass, and attribute text labels could be invisible immediately after loading a model and only appeared after moving the model, zooming, or selecting an element.
* CSS2D label placement could be broken when code assigned a fixed `translateZ(0)` transform to label elements, replacing the renderer-managed screen transform.
* Class and hyperclass text could become unreadable at some zoom levels when label font sizing had no practical readable floor.
* Empty or missing class icon paths could leave label rendering in a fragile state during model load.
* Dynamic module imports could keep stale label-rendering code in the browser cache when cache-bust query strings were not updated together.
* Model refresh could leave previous class or hyperclass label registry state active if registries were not cleared before re-rendering.
* `rg` was not available in the environment; the repo now provides `rg.cmd`, `rg.ps1`, and `scripts/bootstrap_ripgrep.ps1`.
* `it_infrastructure_world_complete_structure.json` was removed from the model set and must not remain in manifests, tests, or large-model special-case references.
* The satellite models use distinct entity ID namespaces to avoid cross-model collisions.
* AI Support now needs provider-specific model presets, optional custom model entry, reasoning effort selection where supported, and pink section styling.

Regression coverage required for these issues:

* Load models in Edit and Tests and confirm class, hyperclass, and attribute names are visible before any pan, zoom, fit, move, or selection.
* Inspect label metrics after load and require non-empty CSS transforms, non-zero bounding boxes, readable font sizes, and placement inside the viewport.
* Repeat label checks after zoom in, zoom out, pan, fit, overview drag, element selection, and switching between 2-D and 3-D.
* Load a satellite model and verify label font sizes remain readable at near, default, and far zoom distances.
* Restart the server and validate both manifests after removing or adding model files.
* Keep AI keys out of model JSON, exports, collaboration drafts, diagnostics, and debug logs.
* Run `py tools\validate_models.py` and require all model IDs to be globally unique.

## 3. Prerequisites

From the repository root:

```powershell
Set-Location C:\projects\openbexi_hbds
```

Check Python:

```powershell
py --version
python --version
python3 --version
```

On Windows, `py` is usually the most reliable command. If `python` or `python3` is not available, use `py` in the commands below.

Check Node.js for JavaScript helper tests and syntax checks:

```powershell
node --version
```

Install Edge or Chrome to run the browser regression suite.

## 4. Static Mode Smoke Test

Static mode verifies that the browser UI can be served without the Python API.

Start a static server:

```powershell
py server.py --static-only --port 8000
```

Open:

```text
http://127.0.0.1:8000/index.html
```

Validate:

* The shell loads.
* The menu shows `Models`, `Edit`, `Tests`, `Query`, and `Help`, in that order. Connection status is immediately left of the square tree toggle at the upper left.
* The connection indicator shows not connected.
* Models can be viewed if JSON assets are served.
* Browser console has no fatal module-loading errors.
* `/api/health` returns `404` because API routes are disabled.
* private paths such as `/server.py`, `/.git/HEAD`, `/AI_KEY/`, `/models/.backups/`, and directory listings return `404` for both `GET` and `HEAD`.
* responses include the documented content security, frame, referrer, permissions, and content-type headers.

Stop the static server with `Ctrl+C`.

Do not substitute `py -m http.server` from the repository root. That command does not enforce the application's public-file allowlist.

## 5. Connected Server Mode

Connected mode is the main integration mode.

Start the local server:

```powershell
py server.py --host 127.0.0.1 --port 8010
```

Open:

```text
http://127.0.0.1:8010/index.html
```

For regression runs, enable UI debug logging before exercising Models, Edit, or Tests. Either use the in-app Debug Logging toggle, or open dynamic views with `debug=1`, for example:

```text
http://127.0.0.1:8010/test_dynamic_hbds_layout.html?modelsPath=HBDS/&debug=1
http://127.0.0.1:8010/test_dynamic_hbds_layout.html?modelsPath=test_models/&debug=1
```

Expected debug output:

* `.codex_server_access.log` records server requests.
* `.codex_server_err.log` remains empty for passing runs.
* `debug_logs/*.jsonl` contains client and server timing events for each active UI session.

Validate:

* The shell menu shows `v` followed by the current contents of `VERSION`.
* The connection indicator turns green/connected.
* Stopping the server turns the indicator red/not connected after polling catches up.
* Restarting the server reconnects the UI.
* `HBDS/structures_manifest.json` registers production structures. Startup does not regenerate or modify `test_models/test_models_manifest.json`.
* Loading a large model such as `satellite_world_complete_structure2.json` shows a centered non-blocking canvas progress bar instead of a blank or frozen canvas.

## 6. Port In Use Check

If port `8010` is already in use:

```powershell
netstat -ano | findstr :8010
```

Then either stop the process that owns the port or start the server on a different port:

```powershell
py server.py --host 127.0.0.1 --port 8011
```

Open:

```text
http://127.0.0.1:8011/index.html
```

## 7. Models View Test

Open the main shell and select `Models`.

Validate:

* `Select a HBDS Model` is available.
* `Enable 3-D View` is available.
* `Fit Model` is available.
* Save and layout algorithm edit controls are not shown in Models view.
* Zoom in and zoom out still work.
* The overview/minimap is visible and tracks the current viewport.
* Loading multiple models updates the diagram and overview.
* Loading a model with text labels shows class, hyperclass, attribute, and link labels immediately before any interaction.
* Switching between 2-D and 3-D does not break rendering.

Recommended model coverage:

* a simple model, for example `human.json`
* a linked model, for example `bridge_road_links.json`
* a hyperclass model
* a larger model, for example a satellite model

## 8. Edit View Test

Select `Edit` from the shell.

Validate:

* The model selector reads from `HBDS/structures_manifest.json`.
* A blank workspace is available after reset.
* Class, hyperclass, and attribute name labels are visible immediately after loading a model, before moving, zooming, pressing Fit, or selecting any element.
* Label DOM nodes have non-empty renderer transforms and non-zero bounds immediately after load.
* Fit uses most of the available canvas without clipping the model or hiding labels.
* Legacy/generated `metadata.layout.fit` values are normalized to the current model bounds and canvas aspect on load.
* Saving after pan, zoom, overview pan, or `Fit Model` stores the current user view in `metadata.layout.fit`.
* Reloading a saved model restores the saved user view instead of recalculating it.
* Models with one or two classes use a smart fit margin so the classes do not appear oversized after load or `Fit Model`.
* The overview/minimap is visible, tracks zoom/pan/fit, and dragging the blue viewport square pans the main canvas.
* Save commits a new database revision under `HBDS/<structure>/` in connected mode.
* Existing production saves retain the previous complete generation under the structure's `.snapshots/` directory.
* The JSON panel reflects the current model.
* `AI Support` appears below `Model`, is collapsed by default, and does not trigger AI network calls on page load.

Manual edit workflow:

1. Load a model.
2. Search the Model Tree by name, ID, type, attribute text, and link endpoint.
3. Select a class, hyperclass, attribute, and link from the Model Tree and confirm canvas and property panel selection stay synchronized.
4. Shift-click class or hyperclass rows in the Model Tree to build a multi-selection.
5. Add a hyperclass.
6. Add a class.
7. Add attributes to the selected class.
8. Add multiple attributes through Bulk Attributes and confirm duplicate names are rejected.
9. Move a selected attribute up and down and confirm its data is preserved.
10. Duplicate selected class or hyperclass nodes and confirm new IDs, offset positions, and copied rendering.
11. Copy and paste selected class or hyperclass nodes and confirm pasted nodes get new IDs and offset positions.
12. Add a link between two elements.
13. Select a link and verify the delete button reads `Delete selected link`.
14. Swap the selected link source and target, then apply `auto`, `horizontal`, `vertical`, `direct`, and `orthogonal` route presets.
15. Export Selected and confirm the JSON includes selected nodes, selected hyperclass descendants, and only links whose endpoints are included.
16. Select an attribute and click `Delete Attribute`.
17. Delete the selected link.
18. Move a class in 2-D mode.
19. Switch to 3-D and rotate the scene.
20. Switch back to 2-D and verify layout is preserved.
21. Save.
22. Reload the model and verify the saved changes are present.

AI Support manual workflow:

1. Expand `AI Support`.
2. Confirm provider choices include `ChatGPT/OpenAI`, `ChatGPT / Manual`, `Claude/Anthropic`, `Local/Ollama`, and `Custom OpenAI-compatible`.
3. Confirm the section accent is pink and still readable in collapsed and expanded states.
4. Select `ChatGPT/OpenAI` and confirm model presets include valid API model IDs such as `GPT-5.5`, `GPT-5.4`, `GPT-5.4 Mini`, and `GPT-4.1`.
5. Select a reasoning-capable OpenAI model and confirm the Reasoning Effort combo offers `none`, `low`, `medium`, `high`, and `xhigh`.
6. Select `Custom model...` and confirm the custom model text field appears without losing the provider selection.
7. Select `ChatGPT/OpenAI` and confirm the API key field appears only when the server does not report configured credentials.
8. Confirm the API key field is masked by default and the show/hide toggle works.
9. Enter a valid transient API key and confirm the connection status automatically turns green after provider validation, without pressing `Reconnect`.
10. Enter an invalid transient API key and confirm the connection status turns red and shows the provider cause, for example an invalid key, unavailable model, billing, or permission error.
11. Confirm `Reconnect` reruns the same real provider validation and never reports green without a provider success.
12. Select `Local/Ollama` and confirm no key field is required while Base URL is visible.
13. Select `Custom OpenAI-compatible` and confirm Base URL is required while API key remains optional.
14. Confirm operation modes include generation, validation, improvement, repair, explain selection, and improve selection.
15. Enter an HBDS request and click `Send Request`.
16. With the default backend configuration and no transient key, confirm the server-prepared prompt requires JSON-only HBDS output, layout `none`, computed element positions, selected model, and selected reasoning effort.
17. Select `ChatGPT / Manual` and confirm no API key, Base URL, model, or reasoning controls are required.
18. In manual mode, click `Generate Prompt`, then confirm `Copy Prompt`, `Open ChatGPT`, `Paste AI Response`, and `Validate Response` are visible.
19. Click `Open ChatGPT` and confirm it opens `https://chatgpt.com/` in a separate tab without sending credentials from HBDS.
20. Paste a Markdown-fenced response and confirm validation rejects it.
21. Paste valid HBDS JSON with `metadata`, `hypergraph.class`, `hypergraph.link`, valid IDs, valid references, and numeric positions for all elements; confirm `Apply AI Result` becomes enabled.
22. Confirm provider responses that use common AI aliases such as `kind`, `attribute`, `source`, and `target` are normalized to HBDS fields `type`, `attributes`, `sourceClassId`, and `targetClassId` before validation.
23. When testing real provider calls, either enable `HBDS_AI_ENABLED` with a server environment key or provide a transient UI key for providers that require one.
24. Confirm provider text is shown in the preview and `Apply AI Result` is enabled only when a valid HBDS model response is parsed.
25. Confirm AI configuration and keys are not written into the JSON preview, saved model, selected export, collaboration presence, or collaboration draft.
26. Click `Apply AI Result` and confirm a dedicated `AI Changes Preview` window opens before any model is saved.
27. Confirm the diff window offers individual checkboxes and before/after details for class fields, attributes, links, metadata, and semantic entities; renames and removals are highlighted.
28. Confirm the diff window `Close` button is in the bottom action row, and the action buttons stay on one row on desktop with distinct preview, new-model, save, cancel, and close colors.
29. Confirm removed or renamed existing elements require the destructive-change checkbox before preview, `Apply and Save`, or `Apply as New Model` can run.
30. Click `Preview on Canvas` and confirm the selected changes display with their proposed positions, the saved AI JSON keeps its layout metadata such as `layout.algorithm = "none"`, and no model file is saved by preview alone.
31. Click `Rollback AI Apply` after preview and confirm the previous model returns.
32. Click `Apply as New Model` from the diff window and confirm the AI model displays on the canvas, appears in the model selector, and is saved as a registered `HBDS/` structure in Edit mode or `./test_models/` in Tests mode.
33. Select `Validate current model` or `Improve current model`, apply the result to the same selected file, and confirm rollback restores the previous saved model content.
34. Apply an AI result as a new model, then click `Rollback AI Apply` and confirm the newly-created AI model is deleted and the previous selection is restored.
35. Confirm `Delete Model` appears in `Session` between `Save` and `Reset`, requires confirmation, keeps a backup under `.backups`, refreshes the selector/manifest, and refuses protected default models unless an explicit API override is used.
36. Confirm `/api/ai/apply`, `/api/ai/rollback`, `DELETE /api/models/{modelName}`, and `DELETE /api/model-files/{scope}/{modelName}` are present in Swagger and match the browser behavior above.

## 9. Tests View Test

Select `Tests` from the shell.

Validate:

* The model selector reads from `test_models/test_models_manifest.json`.
* Class, hyperclass, and attribute name labels are visible immediately after loading a test model, before any canvas interaction.
* Label DOM nodes have non-empty renderer transforms and non-zero bounds immediately after load.
* Fit uses most of the available canvas without clipping the model or labels.
* Legacy/generated `metadata.layout.fit` values are normalized to the current model bounds and canvas aspect on load.
* Saving after pan, zoom, overview pan, or `Fit Model` stores the current user view in `metadata.layout.fit`.
* Reloading a saved test model restores the saved user view instead of recalculating it.
* Test models with one or two classes use a smart fit margin so the classes do not appear oversized after load or `Fit Model`.
* The overview/minimap is visible, tracks zoom/pan/fit, and dragging the blue viewport square pans the main canvas.
* The collaboration panel is enabled for Tests when another client edits the same test model.
* Saving a test model writes under `./test_models/`.
* Reset changes the selector summary back to `Blank workspace`.
* Scenario Suite can run from the Tests panel.

Scoped save test:

1. Open `Tests`.
2. Load or create a model.
3. Save as a test model.
4. Confirm the file exists under `test_models/`.
5. Confirm it does not appear under `models/`.

## 10. Help And API Documentation

Open `Help` from the shell.

Validate:

* Help opens as a panel.
* Keyboard/help content is grouped under Help.
* The comprehensive `User Guide` section is present and covers model loading, navigation, editing classes/hyperclasses/attributes/links, layout/view controls, saving, deleting, collaboration, AI Support, ChatGPT manual workflow, API key handling, AI request/validation, Preview on Canvas, apply/save, rollback, and Edit versus Tests save locations.
* API documentation link opens a readable HTML documentation page.
* OpenAPI link or direct URL can return JSON.

Direct checks:

```powershell
Invoke-RestMethod http://127.0.0.1:8010/api/health
Invoke-RestMethod http://127.0.0.1:8010/api/openapi.json
```

Open in browser:

```text
http://127.0.0.1:8010/api/docs
http://127.0.0.1:8010/api/openapi.json
```

Expected:

* `/api/docs` is readable API documentation.
* `/api/openapi.json` is JSON because it is meant for tools and clients.

## 11. Automatic Manifest Generation

The server regenerates both manifests every time `server.py` starts.

Files:

```text
models/models_manifest.json
test_models/test_models_manifest.json
```

Validation procedure:

1. Stop the server.
2. Add a temporary `.json` model file under `models/` or `test_models/`.
3. Start the server.
4. Confirm the file appears in the matching manifest.
5. Delete the temporary file.
6. Restart the server.
7. Confirm the deleted file is removed from the manifest.

Expected manifest entry format:

```json
{
  "value": "models/example_model.json",
  "label": "example model",
  "description": "example model"
}
```

Rules:

* hidden files are ignored
* manifest files are ignored
* removed model files, including `it_infrastructure_world_complete_structure.json`, are removed from the manifest after server restart
* `_` and `-` are converted to spaces in labels
* description matches the label

## 12. API Integration Tests

Health:

```powershell
Invoke-RestMethod http://127.0.0.1:8010/api/health
```

List server models:

```powershell
Invoke-RestMethod http://127.0.0.1:8010/api/models
```

Load a model:

```powershell
Invoke-RestMethod http://127.0.0.1:8010/api/models/human.json
```

Load a scoped test model:

```powershell
Invoke-RestMethod http://127.0.0.1:8010/api/model-files/test_models/layout_001_single_class_few_attributes.json
```

OpenAPI:

```powershell
$spec = Invoke-RestMethod http://127.0.0.1:8010/api/openapi.json
$spec.openapi
$spec.paths.PSObject.Properties.Name
```

AI support endpoints:

```powershell
Invoke-RestMethod http://127.0.0.1:8010/api/ai/providers
Invoke-RestMethod http://127.0.0.1:8010/api/ai/connection -Method Post -ContentType 'application/json' -Body '{"providerId":"chatgpt-manual"}'
Invoke-RestMethod http://127.0.0.1:8010/api/ai/prompt -Method Post -ContentType 'application/json' -Body '{"providerId":"openai","modelName":"gpt-5.5","reasoningEffort":"xhigh","operationMode":"generate","requestText":"Generate a small HBDS model"}'
Invoke-RestMethod http://127.0.0.1:8010/api/ai/apply -Method Post -ContentType 'application/json' -Body '{"scope":"models","operationMode":"generate","saveMode":"new","requestedName":"AI Smoke","model":{"metadata":{"name":"AI Smoke","layout":{"algorithm":"none"}},"hypergraph":{"class":[],"link":[]}}}'
```

Expected:

* `/api/ai/providers` reports provider capability metadata and whether real AI calls are enabled.
* `/api/ai/connection` validates provider credentials and model access when a server key or transient UI key is available, and returns provider error causes without exposing secrets.
* OpenAI provider metadata includes valid API model presets such as `gpt-5.5`, `gpt-5.4`, `gpt-5.4-mini`, and `gpt-4.1`, plus reasoning-effort support where applicable.
* `ChatGPT / Manual` provider metadata reports `manualWorkflow: true` and never requires an API key.
* Provider responses never expose secret values or environment variable values.
* `/api/ai/prompt` returns a deterministic `hbds-ai-prompt-v1` enhanced prompt and attempts the selected API provider call when `HBDS_AI_ENABLED` is true or when a transient user key is supplied.
* `/api/ai/prompt` must never call an external provider for `ChatGPT / Manual`; it only prepares a copy/paste prompt.
* The enhanced prompt requires JSON only, valid HBDS JSON, layout `none`, computed positions, selected model, and selected reasoning effort.
* AI model responses using common aliases are normalized before validation: `kind` to `type`, `attribute` to `attributes`, and `source`/`target` to `sourceClassId`/`targetClassId`.
* `/api/ai/apply` saves normalized AI models to `models` or `test_models`, refreshes manifests, returns the saved model, and never accepts or returns provider keys.
* `/api/ai/rollback` saves a previous HBDS snapshot over the selected model after validate/improve apply.
* `DELETE /api/models/{modelName}` and `DELETE /api/model-files/{scope}/{modelName}` move models to `.backups`, refresh manifests, clear drafts, and publish `model.updated`.
* Real AI provider calls are disabled unless `HBDS_AI_ENABLED` is explicitly enabled or a transient user key is supplied; user-provided keys are transient and must not appear in responses, logs, saved models, exports, or collaboration state.

Server-Sent Events can be manually checked in a browser by opening:

```text
http://127.0.0.1:8010/api/events?clientId=manual-check&clientName=Manual%20Check
```

Expected:

* the stream connects
* events appear when another tab joins, publishes a draft, saves, or disconnects

## 13. Collaboration Test

Use connected server mode.

Setup:

1. Open `http://127.0.0.1:8010/index.html` in browser window A.
2. Open the same URL in browser window B, or a separate browser profile.
3. In both windows, select `Edit` or `Tests`.
4. Load the same model in both windows.

Expected:

* The floating collaboration panel appears only when another user is active on the same model.
* The panel header shows `Live Collaboration`, `Others' View`, user count connected to the current model, and a user dropdown.
* The panel is movable.
* The panel is resizable.
* The preview can zoom in, zoom out, and fit.
* The panel does not appear in Models view.
* Presence updates show the remote user's selection, viewport, status, and model name without marking the remote user as editing.
* Editing updates mark the remote user as dirty and enable the correct collaboration choices.
* Remote disconnect or draft clear removes the remote user from the panel without leaving stale warnings.

Live presence workflow:

1. In window A and window B, load the same model and make no edits.
2. In window B, select a class, select an attribute, select a link, zoom, pan, and fit the view.
3. In window A, confirm the remote selection and viewport information update without requiring a full model merge.
4. Close window B.
5. Confirm window A removes the remote user after the leave or draft-clear event.

Draft publishing workflow:

1. In window B, move one class, edit a class name, edit an attribute name, and edit a link style.
2. In window A, confirm the collaboration panel updates after each action.
3. Confirm normal editing in window B remains responsive while drafts are publishing.
4. Confirm the wait/loading popup does not appear during ordinary selection, movement, or property edits.
5. In browser DevTools, inspect the hidden diagnostics output when available:

```javascript
JSON.parse(document.getElementById('collaboration-performance-diagnostics')?.textContent || '{}')
```

Expected diagnostics:

* `draft.build.presence`, `draft.build.dirty`, `draft.publish`, `draft.network`, `panel.render`, `diff.compute`, and `preview.build` appear after exercising those paths.
* Duplicate or coalesced draft counters may increase during rapid edits.
* Slow samples are rare during ordinary edits and should correspond to genuinely expensive work.

Lightweight draft and full snapshot fallback:

1. In window B, make several small edits within 15 seconds.
2. In window A, confirm remote status, summary, selection, and operations continue to update even when the full model snapshot is omitted.
3. Confirm `Use Theirs` is disabled when the selected remote draft has no current full snapshot.
4. Confirm `Merge Both` is enabled when safe operations are present.
5. Wait for the next full snapshot interval, or force a larger edit that includes a snapshot.
6. Confirm `Use Theirs` becomes available when a current full snapshot is received.

Performance pass criteria:

* ordinary local edits should feel immediate
* remote draft updates should appear without freezing the editor
* panel rendering should not block canvas interaction
* preview generation should be throttled and should not run on every presence update
* full snapshots should not be sent on every small edit
* the wait/loading popup should appear only for genuinely long-running work, such as server load/save, large merge, or large preview generation

## 14. Remote Changes Vs Mine

With two browser windows on the same model:

1. In window B, move a class.
2. In window A, inspect `Remote changes vs mine`.
3. Confirm the movement appears with old and new position values.
4. In window B, rename an attribute.
5. Confirm the attribute change appears with the owning class or hyperclass.
6. In window B, change link style or route properties.
7. Confirm the link change appears with source/target context.
8. Add enough changes to overflow the section.
9. Confirm the change list scrolls inside `Remote changes vs mine`.

Expected:

* added, removed, moved, and updated rows are visually distinct
* timestamps appear on all rows
* old timestamps are not overwritten by later updates
* repeated unchanged differences do not create duplicate rows
* omitted full snapshots show operation summaries instead of stale model differences
* preserved previews are labelled clearly when the latest update is lightweight

Operation-based merge coverage:

1. In window B, move a class.
2. In window A, choose `Merge Both` and confirm the move applies.
3. Reload the model from the server and confirm the move persists.
4. In window B, rename a class and change its rendering.
5. In window A, choose `Merge Both` and confirm both fields apply.
6. In window B, add a class, add a link to it, rename the new class, and move it.
7. In window A, choose `Merge Both` and confirm the new class and link apply together.
8. In window B, delete an existing link.
9. In window A, choose `Merge Both` and confirm the link is removed.
10. In window B, delete an existing class.
11. In window A, choose `Merge Both` and confirm the class and its links are removed.
12. In window B, change a class parent hyperclass.
13. In window A, choose `Merge Both` and confirm both `parentClassId` and parent `children` membership are correct.

Fallback merge coverage:

1. In window B, use JSON editing, reset, duplicate/paste, or another complex edit path.
2. In window A, confirm the UI falls back to full snapshot merge when operations are not sufficient.
3. Confirm no partial operation merge is offered for an incomplete operation buffer.

## 15. Conflict Choice Test

Use two browser windows on the same model.

`Merge Both`:

1. In window A, change class name.
2. In window B, move a different class.
3. In window A, choose `Merge Both`.
4. Verify final model contains both changes.

`Use Theirs`:

1. In window B, make a visible change.
2. In window A, choose `Use Theirs`.
3. Verify window A adopts window B's diagram.

`Keep Mine`:

1. In window A, make a local change.
2. In window B, make a remote change.
3. In window A, choose `Keep Mine`.
4. Verify window A keeps its local diagram and saves it.

Expected:

* simple non-conflicting changes can merge
* conflicting same-property changes warn or require a manual choice
* action buttons remain compact and readable
* `Use Theirs` is unavailable when only lightweight operations are present
* `Keep Mine` clears or ignores the remote draft and allows saving the local state
* stale server revisions return conflict warnings instead of overwriting remote saves

Save conflict workflow:

1. In window A and window B, load the same server model.
2. In window B, make a change and save.
3. In window A, make a different local change without reloading.
4. Try to save in window A.
5. Confirm the UI blocks or warns about the remote edit and presents `Merge Both`, `Use Theirs`, or `Keep Mine`.
6. Resolve with `Merge Both` and save.
7. Reload in both windows and confirm the final model is correct.

Same-field conflict workflow:

1. In window A, rename class `X` to one value.
2. In window B, rename the same class `X` to a different value.
3. In window A, choose `Merge Both`.
4. Confirm a merge conflict warning appears and neither value is silently lost.
5. Resolve with `Use Theirs` or `Keep Mine`.
6. Save and reload to confirm the selected resolution persists.

## 16. External Client Collaboration Test

External clients can interact through HTTP.

Recommended approach:

* use `/api/drafts/{scope}/{modelName}/clients/{clientId}` for live draft state
* use `/api/models/{modelName}/ops` for element-level server operations
* use `/api/events` to observe updates

Example draft publish shape:

```json
{
  "clientName": "External Python Client",
  "mode": "editing",
  "dirty": true,
  "isDirty": true,
  "operations": [],
  "selection": {
    "selectedElementId": "class_1"
  },
  "model": {
    "hypergraph": {
      "class": [],
      "link": []
    }
  }
}
```

Validate:

* browser UI shows the external client in the collaboration dropdown
* selection and draft status appear
* clearing the draft removes the external client panel state
* operation-only drafts show readable operation summaries
* operation-only drafts can be merged when the base model revision matches
* stale operation drafts return a conflict instead of overwriting changed fields

Example operation draft shape:

```json
{
  "clientName": "External Python Client",
  "mode": "editing",
  "dirty": true,
  "isDirty": true,
  "baseModelRevision": "revision-from-loaded-model",
  "modelOmitted": true,
  "operations": [
    {
      "type": "updateClass",
      "targetId": "class_1",
      "patch": {
        "name": "Updated by external client"
      }
    }
  ],
  "selection": {
    "selectedElementId": "class_1"
  }
}
```

External client operation checks:

1. Load a model through `/api/models/{modelName}` and record its revision.
2. Publish an operation-only draft using the revision as `baseModelRevision`.
3. Confirm the browser shows the external draft without requiring a full model snapshot.
4. Merge from the browser and confirm the operation applies.
5. Publish a stale operation draft after another client changes the same field.
6. Confirm merge reports a conflict.
7. Clear the external draft and confirm the browser panel removes it.

## 17. Large-Model Collaboration Performance Test

Use this section whenever collaboration publishing, remote draft handling, preview generation, merge/diff rendering, or wait/loading behavior changes.

Large model setup:

1. Start connected server mode.
2. Open two browser windows or two browser profiles.
3. In both windows, open `Edit`.
4. Load the largest available model from `models/`. If no large model exists, use the densest linked or hyperclass model available.
5. Fit the model in both windows.
6. Open browser DevTools in both windows.

Rapid edit workload:

1. In window B, drag 10 different classes in sequence.
2. Rename 10 classes or hyperclasses.
3. Rename 10 attributes.
4. Change 5 link styles or route presets.
5. Add 5 classes.
6. Add 5 links.
7. Delete 2 links.
8. Delete 1 non-critical class.
9. Reparent one class into a hyperclass and then back out.
10. Continue interacting with the canvas while updates publish.

Expected large-model behavior:

* window B remains responsive while publishing drafts
* window A receives remote updates without freezing normal pan, zoom, or selection
* the collaboration panel updates are batched and do not visibly stutter on every event
* full snapshots are throttled and are not sent after every small edit
* operation updates are used for safe class, link, attribute, move, create, delete, and parent-change paths
* complex unsupported paths fall back to full snapshots without offering incomplete operation merges
* preview generation is throttled and does not block ordinary editing
* merge/diff rendering is bounded and long lists remain scrollable
* the wait/loading popup appears only during genuinely long-running work
* the centered canvas collaboration progress indicator appears only after the delayed threshold for long preview, diff, merge, apply, or server sync work
* the centered canvas collaboration progress indicator uses `pointer-events: none` and does not prevent selecting, moving, panning, or zooming the model
* no browser console errors appear

Performance diagnostics check:

1. In each browser window, run:

```javascript
JSON.parse(document.getElementById('collaboration-performance-diagnostics')?.textContent || '{}')
```

2. Inspect counters and timings.
3. Confirm repeated rapid edits increase coalescing or duplicate-skip counters.
4. Confirm `preview.build` count is much lower than the number of presence or small edit updates.
5. Confirm `diff.compute` is bounded and does not grow with every remote update.
6. Confirm slow samples have a clear reason, such as large preview or merge work.

Large-model pass criteria:

* collaboration remains correct after the workload
* `Merge Both`, `Use Theirs`, and `Keep Mine` still produce correct final models
* save conflict detection still blocks unsafe saves
* normal edits feel responsive in both windows
* large-model collaboration does not create excessive wait popups
* remote presence and live preview continue to work
* no unnecessary full snapshots are sent or rendered during rapid small edits

## 18. Sequential Live Remote Operations Regression

Use this section whenever `Live Collaboration`, draft publishing, remote draft refresh, merge policy, or the `Remote operations` UI changes.

Automated command:

```powershell
py scripts\collaboration_browser_regression.py
```

The browser regression opens two real clients and publishes a sequence of operation-only drafts from one remote client. The receiving client must update the visible `Remote operations` list for each draft in real time, with no stale operation rows and no `No diagram differences detected` placeholder while operations exist.

Sequential operation coverage:

* class rename
* class move and position values
* combined class update with name, position, attributes, parent hyperclass, fill color, border color, corner radius, and text color
* class rendering update with material, opacity, attribute shape and size, connection style, and font family
* layout display operation
* font display operation
* scene/background display operation
* viewport/view display operation
* link update with name, label text, line color, width, and arrowhead type
* class create with name, parent, position, and attributes
* class delete
* link create with name, source, and target
* link delete

Expected sequential behavior:

* every publish replaces the previous remote operation text for that same client
* new property names and values appear without waiting for a full snapshot
* prior unique values disappear when the next draft arrives
* merge is enabled for mergeable class and link CRUD operations
* merge is disabled for layout, font, scene, and view display-only operations
* normal sequential updates do not show a wait/loading popup
* normal sequential updates do not show the canvas collaboration progress indicator
* the canvas collaboration progress indicator appears for genuinely long work, explains the active task, and does not block pointer interaction
* expensive remote preview and diff rendering is deferred so selection, movement, pan, and zoom stay responsive during collaboration updates
* each remote operation update appears within the browser regression timing budget
* the mixed operation matrix still renders all covered operation types and disables merge when non-mergeable display operations are present

## 19. Second-Page Model Selection Collaboration Latency Regression

Use this section whenever collaboration startup, model selection, edit-mode controls, draft cleanup, or remote draft refresh changes.

Automated command:

```powershell
py scripts\collaboration_browser_regression.py
```

The browser regression includes a dedicated `human_and_car_links.json` workflow:

1. Open a first real browser client on `human_and_car_links.json` in edit mode.
2. Open a second real browser client in edit mode with no model selected.
3. Select `human_and_car_links.json` on the second client.
4. Verify the model-select `change` dispatch stays under the latency budget.
5. Verify the second client loads the model, does not show a wait/loading popup, and does not show the canvas collaboration progress indicator for the normal selection path.
6. Verify the first client sees the collaboration panel after the second client joins the same model.

Expected output includes:

```text
PASS human_and_car_links second-page selection dispatch=<number>ms value=<selected option>
```

## 20. Rendering And Navigation Regression

2-D checks:

* load simple, linked, hyperclass, and dense models
* verify class, hyperclass, and attribute names appear immediately after load in Edit and Tests before moving, zooming, fitting, or selecting anything
* verify immediate-load label DOM metrics include visible text, non-empty CSS transforms, non-zero bounds, readable font sizes, and viewport placement
* verify legacy/generated `metadata.layout.fit` values adapt to the current canvas aspect and do not leave the loaded model tiny
* save after pan, zoom, overview drag, and `Fit Model` in Edit and Tests, then reload and verify the same saved user view is restored
* load and fit one-class and two-class models, then verify the smart margin keeps classes readable without making them oversized
* pan with right-click drag or trackpad
* zoom with mouse wheel or trackpad
* fit the model and confirm the diagram uses most of the canvas while preserving a small margin
* verify overview viewport updates after load, zoom, pan, and fit
* drag the blue overview viewport square and confirm the main canvas pans in Models, Edit, and Tests
* verify labels and attributes do not overlap badly in standard test models

3-D checks:

* enable 3-D view
* rotate with left mouse drag
* zoom and pan
* verify class/hyperclass surfaces render
* switch back to 2-D and verify the model remains usable

Immediate label load regression:

1. Start connected server mode.
2. Open:

```text
http://127.0.0.1:8010/test_dynamic_hbds_layout.html?modelsPath=HBDS/&manifestPath=HBDS/structures_manifest.json&debug=1&runImmediateLabelRegression=1
```

3. Wait for the status message.
4. Confirm the pass summary reports visible and placed hyperclass, class, and attribute labels.
5. Confirm no action was required before the labels became visible.

Satellite font zoom regression:

1. Start connected server mode.
2. Open:

```text
http://127.0.0.1:8010/test_dynamic_hbds_layout.html?modelsPath=HBDS/&manifestPath=HBDS/structures_manifest.json&debug=1&runSatelliteFontRegression=1
```

3. Wait for the status message.
4. Confirm near, default, and far zoom samples keep readable class, hyperclass, and attribute text.

Model font settings regression:

1. Open Edit or Tests and load `test_models/render_033_font_properties.json`.
2. Change the general Settings > Font size and confirm class, hyperclass, attribute, and link labels update immediately without pan, zoom, move, fit, or selection.
3. Confirm changing the general slider does not clear category-level or element-level font-size overrides.
4. Change Class, Hyperclass, Attribute, and Link font size controls independently.
5. Confirm each dedicated size affects only its own text type, overrides the general size, and clears existing element-level font-size overrides for that same text type only.
6. Change a selected class, hyperclass, attribute, and link label font size in Appearance and confirm the element-level value overrides the category and general size.
7. For attributes, validate every supported font-size storage path:
   * individual attribute override: `attribute.font.size`
   * legacy/nested attribute override: `attribute.rendering.font.size`
   * class-level attribute rendering override: `node.rendering.attributes.font.size`
   * class-level shorthand overrides: `node.rendering.attributes.fontSize` and `node.rendering.attributes.labelFontSize`
8. Change the Attribute font-size control and confirm all attribute font-size override paths listed above are cleared, so every attribute label inherits `metadata.font.attributeSize`.
9. Click `Apply Overall Font To All` and confirm it preserves the current overall font size, clears `metadata.font.classSize`, `metadata.font.hyperclassSize`, `metadata.font.attributeSize`, and `metadata.font.linkSize`, and clears all element-level font-size overrides, including the attribute-specific paths listed above.
10. Save, reload, and confirm general, category-level, and element-level font values persist according to the latest edits.
11. Load `test_models/links_034_extended_arrow_types.json`, change the Link font-size control, and confirm all link `labelFontSize` element overrides are cleared so link labels inherit `metadata.font.linkSize`.
12. Load a dense linked model and confirm link labels remain controlled by link-specific or per-type link sizing and do not regress into large overlap.

## 21. Layout Regression

In Edit or Tests:

1. Load a model with several nodes.
2. Select layout algorithm `grid`.
3. Run optimize.
4. Repeat with `hierarchy`.
5. Repeat with `radial`.
6. Fit the model after each layout.

Validate:

* classes remain visible
* hyperclasses remain readable
* attributes remain tied to their owning class/hyperclass
* links route to expected source/target elements
* no layout control appears in Models view

Run the [layout regression checks](doc/LAYOUT_OPTIMIZATION.md) in an isolated copy:

```powershell
py -3.9 -B scripts/check_project.py --browser-only --browser-suite layout
```

The dense layout suite can take several minutes. To run the remaining browser
checks separately, use `--browser-only --browser-suite ui`. Together, `layout`
and `ui` cover the same browser checks as `all`; `ui` includes readability,
separation, saving, rendering, built-in scenarios, AI review, and collaboration.
Browser and server diagnostics go to temporary files so long runs cannot block
on unread subprocess output pipes; failures include the diagnostic tail.
For a focused rerun, append `--browser-model satellite_world_simple_structure.json`
to the layout command. The filename must identify one of that suite's fixtures.

These checks cover full visual footprints, nested group containment, repeated
optimization, automatic layout selection, zoom, resizing, and save/reload for
all 10 registered production structures and two stress/containment fixtures. They also check
default bold names, the protected title area, snapshot geometry, manual layout
preservation, and links crossing labels or unrelated nodes.
At overview zoom, label sizes must respect the available row spacing; a fixed
pixel minimum must not cause labels to overlap. Zooming in restores detail.

For focused readability checks in Models, Edit, and Tests:

```powershell
py -3.9 -B scripts/check_project.py --browser-only --browser-suite readability
```

This checks complete class and hyperclass names, a larger frameless model title,
title wrapping and clearance from the diagram and overview at desktop and mobile
sizes, and arrowhead visibility after tilting the diagram in 3-D. The layout suite
also checks that simple-satellite link labels stay within 12 pixels of their own
routes in Grid, Radial, and Hierarchy. Labels with backgrounds may cover their
own line; they must remain clear of other relationships and model elements.

For focused link separation and attribute-column checks:

```powershell
py -B scripts/check_project.py --browser-only --browser-suite separation
```

Validate that **Separates links** follows Algorithm, defaults to checked, and
restores its saved preference. Check Grid, Radial, Hierarchy, and None; None
must preserve node positions. Each class and hyperclass must have one horizontal
connector to ATT1, aligned square markers, and no connectors to later rows.
The **Attribute spacing** slider and number control in the 2D attribute
inspector must preview the owner's row gap, reset to 0.02, support undo/redo,
disable in read-only mode, and survive save/reload. Attribute fonts default to
twice the overall size; explicit overrides remain effective.

The README and [Timeline model guide](doc/OPENBEXI_TIMELINE_MODEL.md) use fresh
Models-view screenshots for release 2.6.2. Confirm that the Timeline image shows
Record inside Source, Namespace inside Model, and one Model-to-Render link.

## 22. Model Validation And JSON Editing

Manual validation:

1. Open Edit or Tests.
2. Load a model.
3. Open the JSON section.
4. Modify a property safely.
5. Apply JSON.
6. Confirm the canvas updates.

Invalid JSON test:

1. Enter malformed JSON.
2. Apply JSON.
3. Confirm the UI shows an error and does not corrupt the current model.

Server validation:

* invalid model payloads should return HTTP `400`
* stale saves should return HTTP `409`
* invalid model names should return HTTP `400`

The smoke suite covers these server cases.

## 23. Medium-Risk Modeling Productivity Validation

Validate this section whenever the model tree sidebar, productivity panel, copy/paste behavior, attribute helpers, link helpers, or selected subgraph export changes.

Feature scope:

* model tree sidebar for classes, hyperclasses, attributes, and links
* tree search by name, ID, type, attribute text, and link endpoint
* tree selection and Shift-click multi-selection for class and hyperclass nodes
* duplicate, copy, and paste for selected class and hyperclass nodes
* bulk attribute add with duplicate-name rejection
* selected attribute move up/down
* selected link source/target swap
* selected link route presets
* selected link arrow type, arrow direction, line style, line width, line color, and arrow color
* selected subgraph JSON export

Affected source and documentation files:

```text
test_dynamic_hbds_layout.html
css/test_dynamic_hbds_layout.css
js/test_dynamic_hbds_layout.js
js/hbds_model_productivity.js
scripts/productivity_helpers_test.mjs
README.md
Test_and_Integration.md
Prompt4HDBS_graphi_ simulator.md
```

Manual validation:

1. Open Edit or Tests in connected mode.
2. Confirm the Model Tree is visible, collapsible, and searchable.
3. Load a model and search by class name, ID, type, attribute text, and link endpoint.
4. Click class, hyperclass, attribute, and link tree rows and confirm the canvas and property panel reflect the same selection.
5. Shift-click multiple class or hyperclass rows and confirm the multi-selection status updates.
6. Duplicate selected node rows and confirm new IDs, copied attributes, copied rendering, offset positions, and no unexpected link duplication.
7. Copy and paste selected node rows and confirm the same ID, rendering, and offset behavior.
8. Add multiple attributes with Bulk Attributes and confirm duplicate names are rejected before applying.
9. Move the selected attribute up and down, preserving its name, type, value, and rendering fields.
10. Select a link, swap source and target, then apply `auto`, `horizontal`, `vertical`, `direct`, and `orthogonal` route presets.
11. Select a link and apply arrow types `triangle`, `outline`, `chevron`, `double-chevron`, `triple-chevron`, `filled-triangle`, `hollow-triangle`, `dotted`, `bar-arrow`, `double-bar-arrow`, `cone`, `diamond`, and `none`.
12. Confirm `source-to-target`, `target-to-source`, `bidirectional`, and `none` arrow directions render correctly and save into link `rendering`.
13. Confirm line styles `solid`, `dashed`, `dotted`, `thick`, and `thin` remain independent from arrow type, line width, line color, and arrow color.
14. Load `test_models/links_034_extended_arrow_types.json`, `test_models/render_030_extended_shape_class_bodies.json`, and `test_models/render_031_class_image_gallery.json`; confirm link labels remain readable and arrow heads stay attached to routed link endpoints.
15. Export Selected and confirm the JSON includes selected nodes, descendants of selected hyperclasses, and links where both endpoints are included.
16. Confirm Export Selected does not mutate the active model or current selection.

Expected pass criteria:

* Productivity controls are hidden or disabled when no compatible selection exists.
* Duplicate and paste produce unique IDs and readable names.
* Link helpers operate only on selected links.
* New link rendering fields save, load, show in the property panel, and appear in collaboration diff text.
* Bulk attribute actions do not create duplicate attribute names.
* Export Selected produces valid model JSON without changing the open model.
* The browser console has no new runtime errors during the workflow.

Known limitations:

* Link duplication is intentionally not included.
* Hyperclass duplication does not implicitly duplicate children unless children are selected with it.
* Selected subgraph export is JSON only.
* Model tree drag-to-reparent and inline rename are not included.

## 24. Automated Regression Commands

Run the structural Query checks in an isolated workspace:

```powershell
py -B scripts/check_project.py --skip-browser
py -B scripts/check_project.py --browser-only --browser-suite query
```

The helper suite validates complete typed pipelines, empty selections, unsupported
operations, directed COUPLE parameters and parallel identities, mixed-link exclusion,
legacy attributes, direct versus transitive class/hyperclass inclusion, explicit
membership precedence (including empty layers), deep/shared nesting, real cycles,
immutable source snapshots, and
all shipped model/test fixtures. It also checks the generated 141-name catalog
against the OpenAPI proposal. Browser checks cover navigation placement, equal
connection/tree dimensions, tree state, unsaved edits, preserved selection and
property undo history, automatic live refresh, rejection of old source tickets,
the compact 400-pixel Query sidebar beside the visible diagram, single-line model
selector and functor/element selectors, visible legacy functor descriptions,
grouped Models/Tests choices, synchronized read-only previews, restoration of the
unsaved source, stale-load rejection, load-error recovery, shared panel control
styles and soft section-header colors, three result columns and
name tooltips, fluorescent yellow text and link highlights, unchanged camera/zoom,
automatic highlighting across filtered result pages, highlight clearing and editor-panel
restoration, dynamic typed selectors, keyboard search versus committed inputs,
canonical names and source pages, COUPLE targets in initial and added steps,
CONT/CONTN/HCONT and inverse results, compatible chains, empty results, all three source
views, full-result counts and pagination, Help above Query, vertically stacked
mobile diagram/Query layout and return
to the editor, legacy examples, and active-model queries on a static-only server. The
`all` and `ui` browser suites include these Query checks.

The full `functors` suite checks each of the 141 catalog signatures against its
documented operands. It exercises exact result identities, link orientation and
scalar values through the registered workspace and both browser builders. It
also checks typed empty inputs, all-target unions, inherited choices after a
class change, and moving a composed query from Meta to Instance. The Human And
Car Links fixture verifies 19 adult drivers, 81 residents without a driving link,
and the household membership of all 100 people, including 24 children. The Ford
Focus browser case checks both Chen drivers and the owner. The Mail browser case
traces the dispatch and receipt of TR-L170 to EMP-007 and Elena Morales.

Execution order:

1. Run automated compile, unit/helper, manifest, model, and smoke checks.
2. Run browser regressions.
3. Run manual or interactive collaboration checks only for behavior not already covered by automation.
4. If a test fails, fix the related code or test data, update this guide if expected behavior changed, and rerun the affected checks plus any broader regression that could be impacted.

Automated pass criteria:

* All automated checks must pass.
* `py tools\validate_models.py` must pass; duplicate satellite IDs are no longer an accepted data issue.
* Browser regressions must pass with no significant console errors.
* The run is complete only when no remaining failure requires code changes.

Run Python compile checks:

```powershell
py -m py_compile server.py scripts\smoke_server.py scripts\collaboration_browser_regression.py tools\validate_manifests.py tools\validate_models.py tools\validate_test_models.py tools\lint_model_naming.py
```

Run the full server smoke suite:

```powershell
py scripts\smoke_server.py
```

Validate manifests:

```powershell
py tools\validate_manifests.py
```

This includes the dedicated link rendering regression model `test_models\links_034_extended_arrow_types.json` plus extended arrow coverage in test models 30 and 31.

Validate model metadata and unique IDs:

```powershell
py tools\validate_models.py
```

Validate test model metadata and unique IDs:

```powershell
py tools\validate_test_models.py
```

Lint naming:

```powershell
py tools\lint_model_naming.py
```

Run productivity helper tests:

```powershell
node scripts\productivity_helpers_test.mjs
```

Run AI Support helper tests:

```powershell
node scripts\ai_support_test.mjs
```

Run collaboration draft helper tests:

```powershell
node scripts\collaboration_drafts_test.mjs
```

Run model API client revision tests:

```powershell
node scripts\server_api_test.mjs
```

The server smoke suite also checks stale and missing revisions for both model scopes,
AI apply and rollback, revision-protected deletion, and preservation of rapid-save backups.

Run semantic object-layer, functor, and optional-profile conformance tests:

```powershell
node scripts\hbds_semantics_test.mjs
node scripts\hbds_functors_test.mjs
node scripts\hbds_semantic_profiles_test.mjs
```

These suites require pure-v1 normalization stability, semantic reference/cycle checks, multiple inheritance and membership behavior, deterministic direct/inverse/homogeneous/composed traversal, and opt-in units/temporal/geospatial/fuzzy/prototype validation. They also load the committed semantic model and test fixture.

Run the full browser-level regression:

```powershell
py scripts\collaboration_browser_regression.py
```

This opens real headless Edge/Chrome clients. Rendering checks run with debug diagnostics disabled so pixel sampling cannot mask idle-scheduler defects. The suite verifies delayed image-body invalidation, bounded texture memory, editor and Models-view idle settlement, orbit damping, interrupted gestures, a nonblank mobile canvas, all Tests-view scenarios including semantic reference/profile validation, immediate label loading, satellite font zoom, second-page `human_and_car_links.json` selection latency, AI workflows, and a temporary server model for live drafts, remote operations, merge behavior, and collaboration performance.

Automated collaboration coverage:

* the Models viewer defaults to the new simple satellite model; the retained simple satellite structure renders, and temporary copies preserve edits through save and reload
* shell menu displays `v` followed by the current contents of `VERSION`
* the temporary same-origin server remains available during concurrent asset loading, event streaming, and draft polling without fallback connection errors
* Help includes the comprehensive user guide with AI, model delete, rollback, collaboration, and Edit/Tests save-location guidance
* AI Support panel collapsed by default, pink section styling, provider-dependent credential UI, provider-specific model combo, custom model fallback, reasoning effort payload, and ChatGPT / Manual no-key workflow
* manual ChatGPT workflow prepares a prompt, exposes copy/open/paste/validate controls, rejects Markdown-fenced responses, and enables Apply only for strict valid HBDS JSON
* AI apply opens the dedicated diff window, keeps the close button in the bottom action row, keeps desktop action buttons aligned on one row, uses a grid Preview on Canvas without changing saved layout metadata, saves new AI models, deletes AI-created models from the Session control, and rolls back saved AI apply results
* AI key masking, redacted debug state, no key leakage into model JSON, and no automatic AI result application
* two real browser clients on the same model
* second-page model selection while another client is already active
* live draft publishing from UI edits
* operation-only remote draft display
* merge enablement for safe class and link operations
* link operation summaries for arrow type, arrow direction, arrow color, line color, and line width changes
* merge disablement for display-only or mixed non-mergeable operations
* real-time replacement of `Remote operations` rows without stale text
* class rename, movement, rendering, parent, attribute, create, and delete operation summaries
* link update, create, and delete operation summaries, including expanded arrow rendering fields
* layout, general font, per-type font, scene, and viewport operation summaries
* collaboration performance diagnostics for panel render, draft build, and draft publish
* absence of wait popups and canvas collaboration progress indicators during normal updates
* visible non-blocking canvas progress indicator for intentionally long collaboration work

The dedicated qualification framework also runs three-client server concurrency
and three-browser tests for all-recipient draft awareness, simultaneous independent
and conflicting edits, unsaved local preservation, all three resolution actions,
reconnect/server restart recovery, duplicate/reordered updates, scope isolation,
presence cleanup and final graph/revision convergence. See the
[coverage matrix](tests_and_integration/qualification_matrix.md) for exact bounded
workloads and evidence. Manual review remains useful for sustained human editing,
additional browsers/hardware and behaviors outside those explicit cases.

After automated browser regression, inspect the logs:

```powershell
Get-Item .codex_server_out.log,.codex_server_err.log,.codex_server_access.log
Get-ChildItem debug_logs
```

Expected:

* `.codex_server_err.log` is empty.
* `.codex_server_access.log` has no unexpected `4xx` or `5xx` responses.
* debug JSONL files include `client.function-timing`, `server.function-timing`, and stream events are logged as `server.stream-timing` rather than ordinary slow request timings.

Run JavaScript syntax checks for all JavaScript modules:

```powershell
Get-ChildItem js -Filter *.js | ForEach-Object {
  Get-Content -Raw $_.FullName | node --input-type=module --check
}
```

Run browser label-load regressions in a connected browser:

```text
http://127.0.0.1:8010/test_dynamic_hbds_layout.html?modelsPath=HBDS/&manifestPath=HBDS/structures_manifest.json&debug=1&runImmediateLabelRegression=1
http://127.0.0.1:8010/test_dynamic_hbds_layout.html?modelsPath=HBDS/&manifestPath=HBDS/structures_manifest.json&debug=1&runSatelliteFontRegression=1
```

Run the Tests-view scenario suite in a connected browser:

```text
http://127.0.0.1:8010/test_dynamic_hbds_layout.html?modelsPath=test_models/&manifestPath=test_models/test_models_manifest.json&debug=1&runScenarioSuite=1
```

Run Git whitespace checks:

```powershell
git diff --check
```

## 25. Deep Manual Regression Matrix

Run this matrix before major releases.

Models view:

* load every standard model
* test 2-D/3-D toggle
* test zoom, fit, overview
* verify no edit/save controls are exposed

Edit view:

* load through `HBDS/structures_manifest.json`
* search and select elements through the Model Tree
* create class
* create hyperclass
* add attributes
* bulk add attributes
* reorder selected attributes
* add links
* swap link source and target
* apply link route presets
* duplicate, copy, and paste selected nodes
* export a selected subgraph
* update class and hyperclass rendering properties
* move elements
* save and reload

Tests view:

* load from `test_models/`
* run Scenario Suite
* save a test model
* confirm file is saved under `test_models/`

Help/API:

* open Help
* open API documentation
* open OpenAPI JSON
* verify documentation is readable and links are correct

Collaboration:

* two browser windows on same model
* two browser windows on different models
* external client draft
* live presence without dirty state
* lightweight remote draft update
* full snapshot fallback
* operation-based merge for move, rename, rendering, attribute, create, delete, link, and parent-change paths
* sequential `Remote operations` updates for class, link, layout, font, scene, view, parent, rendering, attribute, create, and delete operations
* `Remote operations` never reports `No diagram differences detected` while operation rows exist
* remote movement
* remote attribute change
* remote link change
* remote class/link create and delete
* `Use Theirs` with a current full snapshot
* `Use Theirs` disabled for operation-only drafts
* `Keep Mine` and follow-up save
* same-property conflict
* different-property merge
* stale operation conflict
* stale save conflict
* preview generation throttling
* panel render batching
* diagnostics output review
* large-model rapid edit workload
* wait/loading popup only for long-running work
* disconnect/reconnect
* panel resize and drag

## 26. Troubleshooting

Port already in use:

```powershell
netstat -ano | findstr :8010
```

Use another port:

```powershell
py server.py --port 8011
```

Browser cache shows old JavaScript or CSS:

* hard refresh with `Ctrl+F5`
* close and reopen the tab
* verify cache-bust query strings changed in HTML

Server disconnected icon:

* check that `server.py` is running
* open `http://127.0.0.1:8010/api/health`
* verify the UI is using the same port as the server

Node.js not installed:

```powershell
node --version
```

If the command is unavailable, install Node.js, reopen the terminal so PATH updates take effect, and rerun the helper tests.

Python command differences:

* Windows usually supports `py`
* macOS/Linux usually use `python3`
* some systems map `python` to Python 3

Collaboration panel not appearing:

* confirm server mode is running
* use Edit or Tests, not Models
* open the same model in a second browser tab/window
* make an edit in the second client
* confirm both clients show connected status

Manifests not updated:

* stop and restart `server.py`
* confirm files are valid `.json`
* hidden files and manifest files are skipped
* run `py scripts\smoke_server.py`

OpenAPI or docs returns JSON when HTML was expected:

* `/api/docs` is the readable documentation page
* `/api/openapi.json` is the machine-readable JSON specification

## AI provider and review regression coverage

Run `py -3.9 -B scripts/check_project.py` to use an isolated copy without local keys. `scripts/ai_provider_test.py` mocks provider transport and covers schema requests, capability-specific parameters, exact Ollama tags, paginated discovery, invalid credentials, unavailable models, rate limits, timeouts, malformed replies, refusals, incomplete output, validation failures, and focused scope preservation. No paid provider calls run in the suite.

The browser suite also checks model discovery without changing the selected model, hidden reasoning controls for unknown models, selected-entity scope, selective save and rollback, cancellation without retries, late responses, and blocked application after local edits. The helper suite covers invalid partial approvals that would leave dangling references. Both Edit and Tests retain revision protection for save/apply/rollback.

For release review, verify Help links to `license.html`, the commercial and exempt-use summaries match `LICENSE.txt`, and licensing links use `mailto:openbexi@gmail.com`. Confirm the personal, student/educator, noncommercial research, and qualifying nonprofit exemptions appear consistently in Help, the licensing page, and the commercial guide. Earlier MIT and Individual Noncommercial notices must remain present. Local PDFs, satellite working data, keys, backups, and browser profiles must remain excluded from Git.

## 27. Release Checklist

Before release:

* run `py -m py_compile server.py scripts\smoke_server.py scripts\collaboration_browser_regression.py tools\validate_manifests.py tools\validate_models.py tools\validate_test_models.py tools\lint_model_naming.py`
* run `py scripts\smoke_server.py`
* run `py tools\validate_manifests.py`
* run `py tools\validate_models.py`
* run `py tools\validate_test_models.py`
* run `py tools\lint_model_naming.py`
* run `node scripts\productivity_helpers_test.mjs`
* run `node scripts\ai_support_test.mjs`
* run `py -3.9 -B scripts\ai_provider_test.py`
* run `node scripts\collaboration_drafts_test.mjs`
* run `node scripts\server_api_test.mjs`
* run `node scripts\hbds_semantics_test.mjs`
* run `node scripts\hbds_functors_test.mjs`
* run `node scripts\hbds_semantic_profiles_test.mjs`
* run `py scripts\collaboration_browser_regression.py`
* run JavaScript syntax checks for all `js/*.js` modules
* run immediate label load and satellite font zoom browser regressions
* run `git diff --check`
* start `py server.py --port 8010`
* verify Models, Edit, Tests, and Help manually
* verify API docs and OpenAPI
* verify a database revision is committed under `HBDS/`
* verify save to `test_models/`
* verify model tree search and selection
* verify productivity tools for duplicate, paste, bulk attributes, link routes, and selected export
* verify collaboration with two browser windows
* verify large-model collaboration performance
* verify operation-based merge and full snapshot fallback
* verify per-change timestamps in collaboration
* verify `Merge Both`, `Use Theirs`, and `Keep Mine`
* verify wait/loading popup behavior during collaboration
* verify server disconnect/reconnect status
* verify no temporary smoke files remain
* review `git status --short`
* update README or this guide if behavior changed

## Windows Release Package Validation

Run `py -B scripts/check_project.py --browser-suite ui` in the source checkout for
the model validators, helper tests, server/API smoke tests and browser UI suite.
Build unsigned packages with `py -B scripts/build_windows.py --arch all`.

On a clean Windows user without an existing HBDS installation, run
`py -B scripts/windows_package_test.py --arch x64 --allow-install --require-upgrade --previous-installer <older-setup.exe>` on x64, or use `--arch arm64` on
ARM64. The test uses temporary installation and data folders. It checks native
runtime architecture, offline editor/Query rendering, API save/reload to the separate
workspace, occupied-port fallback, repeated launch, portable launch, same-version reinstall,
actual previous-version upgrade while running, preservation
of edited/deleted examples and backups, and uninstallation without data loss.
Do not use `--skip-browser` for release acceptance.

The GitHub Windows workflow requires full source qualification before packaging,
runs native checks for both architectures, and combines matching source/native
reports. It retains logs on failure and does not publish releases. See
[release qualification](tests_and_integration/README.md#native-release-qualification)
for artifact acquisition and the combined evidence gate. Windows 10
remains a compatibility target requiring separate desktop acceptance; Windows 11 and
Windows Server hosted checks alone do not establish Windows 10 certification.
Before publishing, confirm `BUILD-INFO.json` names the tagged source commit, compare
the four Windows assets against `SHA256SUMS.txt`, and verify the release's source ZIP,
tar.gz, notes, license links and download links. A public source archive is not an
open-source license grant; keep the Commercial and Exempt Use License intact.

## 28. Expected Clean-Up

After tests, confirm no temporary smoke files remain:

```powershell
Get-ChildItem -Path HBDS,test_models -Recurse -File -Include *_smoke_*.json,zz_deleted_manifest_stale.json
```

Confirm generated backup files are expected before committing:

```powershell
Get-ChildItem -Path HBDS,test_models\.backups -Directory -ErrorAction SilentlyContinue
```

Backup files are useful during manual testing but usually should not be committed unless intentionally preserving fixtures.
