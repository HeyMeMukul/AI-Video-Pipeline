import { useEffect, useRef } from 'react';
import {
  useStudioStore,
  mapBackendScene,
  mapBackendCharacter,
  mapBackendEnvironment,
} from '../store/useStudioStore';
import { StudioEvent, AgentId, EventType } from '../types/events';

const AGENT_MAP: Record<string, AgentId> = {
  director: 'director',
  story_breakdown: 'screenplay',
  story: 'screenplay',
  screenplay: 'screenplay',
  character_bible: 'character',
  character: 'character',
  environment_bible: 'world',
  environment: 'world',
  world: 'world',
  cinematography: 'cinematographer',
  cinematographer: 'cinematographer',
  prompt_builder: 'prompt_alchemist',
  prompts: 'prompt_alchemist',
  prompt_alchemist: 'prompt_alchemist',
  video: 'gpu',
  video_generation: 'gpu',
  gpu: 'gpu',
  qc: 'auditor',
  auditor: 'auditor',
  editor: 'editor',
};

export function useWebSocketHub() {
  const addEvent = useStudioStore((s) => s.addEvent);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<any>(null);

  useEffect(() => {
    let isMounted = true;

    function connect() {
      if (useStudioStore.getState().demoMode || window.location.hostname.endsWith('github.io')) {
        return;
      }
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const host = window.location.host;
      const wsUrl = `${protocol}//${host}/ws`;

      console.log('[CineStorm Live WS] Connecting to:', wsUrl);
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        console.log('[CineStorm Live WS] Connected successfully to backend engine.');
        useStudioStore.setState({ isConnected: true });
      };

      ws.onmessage = (event) => {
        try {
          const raw = JSON.parse(event.data);
          if (raw.type === 'agent_event') {
            const agentKey: AgentId = (raw.data?.ui_agent && AGENT_MAP[raw.data.ui_agent])
              || AGENT_MAP[raw.agent]
              || 'director';

            let eventType: EventType = 'log';
            if (raw.event === 'agent.status' || raw.event === 'started') eventType = 'agent.status';
            else if (raw.event === 'error' || raw.event === 'fatal_error') eventType = 'agent.status';
            else if (raw.event === 'stage.failed') eventType = 'stage.failed';
            else if (raw.event === 'agent.thought') eventType = 'agent.thought';
            else if (raw.event === 'agent.handoff') eventType = 'agent.handoff';
            else if (raw.event === 'artifact.created') eventType = 'artifact.created';
            else if (raw.event === 'qc.verdict') eventType = 'qc.verdict';
            else if (raw.event === 'stage.completed' || raw.event === 'completed') eventType = 'stage.completed';

            const toAgentKey: AgentId | undefined = raw.data?.to ? AGENT_MAP[raw.data.to] : undefined;
            const isErrorEvent = raw.event === 'error' || raw.event === 'fatal_error' || raw.event === 'stage.failed';
            const payload = isErrorEvent
              ? { ...(raw.data || {}), status: 'failed' }
              : raw.data || { status: raw.event };

            const mappedEvent: StudioEvent = {
              id: `live-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
              ts: Date.now() / 1000,
              project_id: raw.project_name || 'project',
              type: eventType,
              agent: agentKey,
              to_agent: toAgentKey,
              payload,
              message: raw.text || `Agent [${agentKey}] live update`,
              severity: isErrorEvent ? 'error' : raw.event === 'agent.handoff' ? 'handoff' : 'info',
            };

            addEvent(mappedEvent);

            const name = raw.project_name || useStudioStore.getState().activeProjectName || 'project';

            // Dynamically update project artifacts in store (map backend snake_case -> SceneModel/etc.)
            if (raw.data?.kind === 'style_lock') {
              useStudioStore.setState((s) => ({
                project: {
                  ...s.project,
                  directorVision: {
                    ...s.project.directorVision,
                    styleLock: String(raw.data.style_lock ?? s.project.directorVision.styleLock),
                    avoidConstraints: Array.isArray(raw.data.avoid)
                      ? raw.data.avoid.map(String)
                      : s.project.directorVision.avoidConstraints,
                  },
                },
              }));
            }
            if (raw.data?.scenes && Array.isArray(raw.data.scenes)) {
              useStudioStore.setState((s) => ({
                project: {
                  ...s.project,
                  scenes: raw.data.scenes.map((sc: any, idx: number) => mapBackendScene(sc, name, idx)),
                },
              }));
            }
            if (raw.data?.characters && Array.isArray(raw.data.characters)) {
              useStudioStore.setState((s) => ({
                project: {
                  ...s.project,
                  characters: raw.data.characters.map((c: any, idx: number) =>
                    mapBackendCharacter(String(c?.character_id ?? `char_${idx}`), c)
                  ),
                },
              }));
            }
            if (raw.data?.environments && Array.isArray(raw.data.environments)) {
              useStudioStore.setState((s) => ({
                project: {
                  ...s.project,
                  environments: raw.data.environments.map((l: any, idx: number) =>
                    mapBackendEnvironment(String(l?.location_id ?? `loc_${idx}`), l)
                  ),
                },
              }));
            }
            if (raw.data?.kind === 'prompt' && Array.isArray(raw.data?.prompts)) {
              useStudioStore.setState((s) => ({
                project: {
                  ...s.project,
                  scenes: s.project.scenes.map((sc, i) => {
                    const p = raw.data.prompts[i];
                    if (typeof p !== 'string' || !p) return sc;
                    return { ...sc, videoPrompt: p, status: sc.clipUrl ? sc.status : 'prompted' };
                  }),
                },
              }));
            }
            // Clip URLs land on their scenes when the video stage reports back
            if (raw.data?.kind === 'clip' && (raw.data?.scene_clips || Array.isArray(raw.data?.clips))) {
              const sceneClips: Record<string, unknown> | undefined = raw.data.scene_clips;
              const clipsArr: unknown[] = Array.isArray(raw.data.clips) ? raw.data.clips : [];
              useStudioStore.setState((s) => ({
                project: {
                  ...s.project,
                  scenes: s.project.scenes.map((sc, i) => {
                    const rawPath = sceneClips
                      ? sceneClips[String(sc.sceneId)]
                      : clipsArr[i];
                    if (typeof rawPath !== 'string' || !rawPath) return sc;
                    const base = rawPath.split('/').pop();
                    return base
                      ? { ...sc, clipUrl: `/api/media/${name}/clips/${base}`, status: 'rendered' }
                      : sc;
                  }),
                },
              }));
            }
            if (raw.data?.final_reel) {
              useStudioStore.setState((s) => ({
                project: {
                  ...s.project,
                  finalReelUrl: `/api/media/${name}/output/final_reel.mp4`,
                  timelineUrl: `/api/media/${name}/output/${name}.timeline`,
                },
              }));
            }
            // Refresh full project state when single-stage or final run completes
            if (raw.event === 'completed' && raw.project_name && raw.project_name === useStudioStore.getState().activeProjectName) {
              void useStudioStore.getState().loadProject(raw.project_name);
            }
          }
        } catch (err) {
          console.warn('[CineStorm Live WS] Parse error:', err);
        }
      };

      ws.onerror = (e) => {
        console.warn('[CineStorm Live WS] Error encountered:', e);
        useStudioStore.setState({ isConnected: false });
      };

      ws.onclose = () => {
        useStudioStore.setState({ isConnected: false });
        if (isMounted && !useStudioStore.getState().demoMode) {
          console.log('[CineStorm Live WS] Closed. Reconnecting in 2s…');
          reconnectTimeoutRef.current = setTimeout(connect, 2000);
        }
      };
    }

    connect();

    return () => {
      isMounted = false;
      if (reconnectTimeoutRef.current) clearTimeout(reconnectTimeoutRef.current);
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [addEvent]);
}
