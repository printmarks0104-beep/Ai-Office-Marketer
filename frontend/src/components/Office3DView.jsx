import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { api } from '../api/client.js';

const STATUS_COLORS = {
  idle: 0x64748b,
  working: 0x3b82f6,
  waiting: 0xf59e0b,
  completed: 0x10b981,
  error: 0xef4444,
};

export default function Office3DView() {
  const mountRef = useRef(null);
  const [officeData, setOfficeData] = useState({ token_cost: 0, agents: [], recent_events: [] });
  const [selectedAgent, setSelectedAgent] = useState(null);
  const [nearbyAgent, setNearbyAgent] = useState(null);
  const [walkMode, setWalkMode] = useState(false);
  const [renderPaused, setRenderPaused] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');

  const agentsRef = useRef([]);
  const walkModeRef = useRef(false);
  const pausedRef = useRef(false);
  const nearbyRef = useRef(null);

  useEffect(() => {
    walkModeRef.current = walkMode;
  }, [walkMode]);

  useEffect(() => {
    pausedRef.current = renderPaused;
  }, [renderPaused]);

  const loadOffice = async () => {
    try {
      const data = await api.getOfficeState();
      setOfficeData(data);
      agentsRef.current = data.agents || [];
      if (selectedAgent) {
        const refreshed = (data.agents || []).find((a) => a.slug === selectedAgent.slug);
        if (refreshed) setSelectedAgent(refreshed);
      }
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadOffice();
    const timer = setInterval(loadOffice, 5000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return undefined;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1222);

    const width = container.clientWidth || 800;
    const height = container.clientHeight || 460;
    const camera = new THREE.PerspectiveCamera(55, width / height, 0.1, 100);
    camera.position.set(0, 8.5, 10.5);
    camera.lookAt(0, 0, 0);

    const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'low-power' });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    // Lighting (lightweight for GTX 750 Ti / CPU WebGL)
    scene.add(new THREE.AmbientLight(0xdbeafe, 0.8));
    const dirLight = new THREE.DirectionalLight(0xffffff, 0.9);
    dirLight.position.set(6, 12, 8);
    scene.add(dirLight);

    // Office floor & subtle grid
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(16, 12),
      new THREE.MeshLambertMaterial({ color: 0x131d33 })
    );
    floor.rotation.x = -Math.PI / 2;
    scene.add(floor);
    scene.add(new THREE.GridHelper(16, 16, 0x2563eb, 0x1e293b));

    // Back wall
    const wall = new THREE.Mesh(
      new THREE.BoxGeometry(16, 3.2, 0.2),
      new THREE.MeshLambertMaterial({ color: 0x0f172a })
    );
    wall.position.set(0, 1.6, -6);
    scene.add(wall);

    // Build reusable agent workstations map
    const agentMeshes = new Map();

    const syncAgentMeshes = (agents) => {
      agents.forEach((agent) => {
        const { x, z, color } = agent.desk || { x: 0, z: 0, color: '#3b82f6' };
        let group = agentMeshes.get(agent.slug);
        if (!group) {
          group = new THREE.Group();
          group.position.set(x, 0, z);

          // Desk
          const desk = new THREE.Mesh(
            new THREE.BoxGeometry(1.7, 0.72, 0.9),
            new THREE.MeshLambertMaterial({ color: 0x334155 })
          );
          desk.position.set(0, 0.36, 0);
          group.add(desk);

          // Monitor
          const monitor = new THREE.Mesh(
            new THREE.BoxGeometry(0.75, 0.45, 0.08),
            new THREE.MeshLambertMaterial({ color: 0x0f172a })
          );
          monitor.position.set(0, 0.96, -0.15);
          group.add(monitor);

          // Stylized low-poly AI Employee avatar
          const torso = new THREE.Mesh(
            new THREE.CylinderGeometry(0.22, 0.28, 0.65, 8),
            new THREE.MeshLambertMaterial({ color })
          );
          torso.position.set(0, 0.9, 0.55);
          torso.name = 'torso';
          group.add(torso);

          const head = new THREE.Mesh(
            new THREE.SphereGeometry(0.2, 10, 10),
            new THREE.MeshLambertMaterial({ color: 0xfde68a })
          );
          head.position.set(0, 1.42, 0.55);
          head.name = 'head';
          group.add(head);

          // Overhead live status beacon
          const beacon = new THREE.Mesh(
            new THREE.SphereGeometry(0.14, 10, 10),
            new THREE.MeshBasicMaterial({ color: STATUS_COLORS[agent.status] || 0x64748b })
          );
          beacon.position.set(0, 1.95, 0.55);
          beacon.name = 'beacon';
          group.add(beacon);

          scene.add(group);
          agentMeshes.set(agent.slug, group);
        }

        const beacon = group.getObjectByName('beacon');
        if (beacon) {
          beacon.material.color.setHex(STATUS_COLORS[agent.status] || 0x64748b);
        }
      });
    };

    // Player marker for WASD walk-in mode
    const playerPos = new THREE.Vector3(0, 1.5, 5.2);
    const keys = {};

    const onKeyDown = (e) => {
      const k = e.key.toLowerCase();
      keys[k] = true;
      if (k === 'e' && nearbyRef.current) {
        setSelectedAgent(nearbyRef.current);
      }
    };
    const onKeyUp = (e) => {
      keys[e.key.toLowerCase()] = false;
    };

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 800;
      const h = container.clientHeight || 460;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener('resize', onResize);

    let animId = 0;
    let clock = 0;
    const animate = () => {
      animId = requestAnimationFrame(animate);
      if (pausedRef.current) return;

      clock += 0.03;
      const agents = agentsRef.current;
      syncAgentMeshes(agents);

      // Animate working agents gently
      agents.forEach((agent) => {
        const grp = agentMeshes.get(agent.slug);
        if (!grp) return;
        const head = grp.getObjectByName('head');
        const beacon = grp.getObjectByName('beacon');
        if (head && agent.status === 'working') {
          head.position.y = 1.42 + Math.sin(clock * 4) * 0.05;
        }
        if (beacon) {
          beacon.position.y = 1.95 + Math.sin(clock * 2.5) * 0.06;
        }
      });

      if (walkModeRef.current) {
        const speed = 0.09;
        if (keys['w'] || keys['arrowup']) playerPos.z -= speed;
        if (keys['s'] || keys['arrowdown']) playerPos.z += speed;
        if (keys['a'] || keys['arrowleft']) playerPos.x -= speed;
        if (keys['d'] || keys['arrowright']) playerPos.x += speed;
        playerPos.x = Math.max(-7.2, Math.min(7.2, playerPos.x));
        playerPos.z = Math.max(-5.2, Math.min(5.5, playerPos.z));

        camera.position.lerp(playerPos, 0.18);
        camera.lookAt(playerPos.x, 1.1, playerPos.z - 3.0);

        // Find nearest agent within interaction radius
        let closest = null;
        let minDist = 2.4;
        for (const agent of agents) {
          const dx = playerPos.x - (agent.desk?.x || 0);
          const dz = playerPos.z - ((agent.desk?.z || 0) + 0.55);
          const dist = Math.hypot(dx, dz);
          if (dist < minDist) {
            minDist = dist;
            closest = agent;
          }
        }
        if (closest?.slug !== nearbyRef.current?.slug) {
          nearbyRef.current = closest;
          setNearbyAgent(closest);
        }
      } else {
        const targetPos = new THREE.Vector3(Math.sin(clock * 0.15) * 1.6, 8.2, 10.2);
        camera.position.lerp(targetPos, 0.05);
        camera.lookAt(0, 0.6, -0.5);
      }

      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
      window.removeEventListener('resize', onResize);
      renderer.dispose();
    };
  }, []);

  const handleSetStatus = async (slug, status, activity) => {
    setError('');
    try {
      await api.updateAgentStatus(slug, status, activity);
      setStatusMsg(`Updated ${slug} to ${status} (0 LLM tokens used).`);
      await loadOffice();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2>3D Virtual AI Marketing Office (Zero-Token Live View)</h2>
            <p className="muted" style={{ margin: 0 }}>
              Built-in lightweight Three.js office for Ryzen 3 / GTX 750 Ti — no paid 3D packs required. Walk with WASD and press E near any desk to inspect an employee.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button className="btn" onClick={() => setWalkMode((v) => !v)}>
              {walkMode ? 'Switch to Overview Camera' : 'Walk In (WASD + E)'}
            </button>
            <button className="btn btn-secondary" onClick={() => setRenderPaused((p) => !p)}>
              {renderPaused ? 'Resume 3D Render' : 'Pause 3D (Low Resource)'}
            </button>
            <button className="btn btn-secondary" onClick={loadOffice}>
              Refresh State
            </button>
          </div>
        </div>
        {statusMsg && <div className="notice" style={{ marginTop: 12 }}>{statusMsg}</div>}
        {error && <div className="error-banner" style={{ marginTop: 12 }}>{error}</div>}
      </div>

      <div className="office-stage">
        <div ref={mountRef} style={{ width: '100%', height: '100%' }} />
        <div className="office-hud">
          <span className="pill ok">Office Token Cost: {officeData.token_cost}</span>
          <span className="pill">{walkMode ? 'Mode: WASD Walk-In' : 'Mode: Overview'}</span>
          {walkMode && nearbyAgent && (
            <span className="pill warn">Press E to inspect {nearbyAgent.name}</span>
          )}
        </div>

        {selectedAgent && (
          <div className="office-inspector">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>{selectedAgent.name}</strong>
              <button className="btn btn-secondary" style={{ padding: '2px 8px' }} onClick={() => setSelectedAgent(null)}>
                Close
              </button>
            </div>
            <div className="muted" style={{ marginTop: 4 }}>{selectedAgent.role_title}</div>
            <div style={{ marginTop: 10, fontSize: 13 }}>
              <div>
                <span className={`status-dot status-${selectedAgent.status}`} />
                Status: <strong>{selectedAgent.status}</strong>
              </div>
              <div style={{ marginTop: 4 }}>Zone: {selectedAgent.desk?.zone}</div>
              <div style={{ marginTop: 4 }}>
                Provider: {selectedAgent.assigned_provider} ({selectedAgent.assigned_model})
              </div>
              <div style={{ marginTop: 6, color: '#cbd5e1' }}>
                Task: {selectedAgent.current_task}
              </div>
            </div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 12 }}>
              <button
                className="btn"
                style={{ padding: '5px 8px', fontSize: 12 }}
                onClick={() => handleSetStatus(selectedAgent.slug, 'working', 'Drafting local campaign deliverable')}
              >
                Set Working
              </button>
              <button
                className="btn btn-secondary"
                style={{ padding: '5px 8px', fontSize: 12 }}
                onClick={() => handleSetStatus(selectedAgent.slug, 'completed', 'Deliverable passed local QA')}
              >
                Set Done
              </button>
              <button
                className="btn btn-secondary"
                style={{ padding: '5px 8px', fontSize: 12 }}
                onClick={() => handleSetStatus(selectedAgent.slug, 'idle', 'Standing by')}
              >
                Set Idle
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="grid-2">
        <div className="card">
          <h3>8 AI Employees Roster (Click to Inspect Desk)</h3>
          <table className="table">
            <thead>
              <tr>
                <th>Employee</th>
                <th>Status</th>
                <th>Provider / Model</th>
              </tr>
            </thead>
            <tbody>
              {(officeData.agents || []).map((agent) => (
                <tr
                  key={agent.slug}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setSelectedAgent(agent)}
                >
                  <td>
                    <strong>{agent.name}</strong>
                    <div className="muted">{agent.desk?.zone}</div>
                  </td>
                  <td>
                    <span className={`status-dot status-${agent.status}`} />
                    {agent.status}
                  </td>
                  <td>
                    {agent.assigned_provider} / {agent.assigned_model}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h3>Live Office Event Stream</h3>
          {(officeData.recent_events || []).length === 0 ? (
            <p className="muted">No office events recorded yet.</p>
          ) : (
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
              {officeData.recent_events.map((ev) => (
                <li key={ev.id} style={{ marginBottom: 8 }}>
                  <strong>[{ev.category}]</strong> {ev.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
