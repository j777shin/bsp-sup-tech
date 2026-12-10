/** Route dispatch only. Screens and reusable controls live in focused modules. */
import * as work from './workspace/work.js';
import * as institutions from './workspace/institutions.js';
import * as concerns from './workspace/concerns.js';
import * as assessments from './workspace/assessment.js';
import * as evidence from './workspace/evidence.js';
import * as actions from './workspace/actions.js';
import * as management from './workspace/management.js';
import * as signals from './workspace/signals.js';
import * as requests from './workspace/requests.js';
import * as signalSummary from './workspace/signal-summary.js';
import * as findings from './workspace/findings.js';
import * as library from './workspace/library.js';
import * as capabilities from './workspace/capabilities.js';
import * as analytics from './workspace/analytics.js';
import * as institutionHub from './workspace/institution-hub.js';
import * as replyReview from './workspace/reply-review.js';
import * as nbfi from './workspace/nbfi.js';
const routes={analytics,'institution-analytics':analytics,institutions:institutionHub,institution:institutionHub,insights:institutionHub,operations:institutionHub,'reply-review':replyReview,start:capabilities,capabilities,home:work,w1:institutions,w7:institutions,c1:library,w3:signals,concerns,w2:assessments,w5:findings,w8:signalSummary,drafting:assessments,w4:requests,evidence,w6:actions,m1:management};
function moduleFor(data,route){return data.nbfi&&(!['institutions','operations','evidence','insights','start','capabilities','analytics'].includes(route.screen)||route.screen==='analytics'&&!data.analytics)?nbfi:(routes[route.screen]||work);}
export function renderWorkspace(data,route,href){return moduleFor(data,route).render(data,route,href);}
export function bindWorkspace(root,api){return moduleFor(api.state.data,api.state.route).bind(root,api);}
