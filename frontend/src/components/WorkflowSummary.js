import React from 'react';
import DataFlowPipeline from './DataFlowPipeline';

export default function WorkflowSummary() {
  return (
    <>
    <DataFlowPipeline />
    <details className="card p-3 mb-3 workflow-howto">
      <summary>How this app works</summary>
      <h5 className="mt-3">UI/UX and User Workflow Summary</h5>
      <p>Three easy steps:</p>
      <ol>
        <li>
          <strong>Select a Game:</strong> The user starts by selecting a "game" from a dropdown menu. 
          The app shows the NY games you can pick from.
        </li>
        <li>
          <strong>Load past results:</strong> Pick a game and bring in its real past winning numbers. 
          The UI displays the progress and status of this process.
        </li>
        <li>
          <strong>Teach the app:</strong> Once results are loaded, the app studies them. 
          The UI shows the training progress and status.
        </li>
        <li>
          <strong>Make Suggestions:</strong> After the model is trained, the user can input numeric features to get a suggestion.
        </li>
        <li>
          <strong>Chat with Agent:</strong> A chat panel is available for the user to interact with a conversational agent.
        </li>
      </ol>
    </details>
    </>
  );
}
