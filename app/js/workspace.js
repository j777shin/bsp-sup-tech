/** Route dispatch only. Screens and reusable controls live in focused modules. */
import * as work from './workspace/work.js';
import * as institutions from './workspace/institutions.js';
import * as concerns from './workspace/concerns.js';
import * as assessments from './workspace/assessment.js';
import * as evidence from './workspace/evidence.js';
import * as actions from './workspace/actions.js';
import * as management from './workspace/management.js';
const routes={home:work,w1:institutions,w7:institutions,c1:institutions,w3:concerns,w2:assessments,w5:assessments,w8:assessments,w4:evidence,w6:actions,m1:management};
export function renderWorkspace(data,route,href){return (routes[route.screen]||work).render(data,route,href);}
export function bindWorkspace(root,api){return (routes[api.state.route.screen]||work).bind(root,api);}
