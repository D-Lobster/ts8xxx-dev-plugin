// EasyEDA Pro native invoke body. Read only. No remembered session or project.
const page = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!page || !page.uuid || !page.parentProjectUuid) throw Error('No active document');
const project = await eda.dmt_Project.getCurrentProjectInfo();
if (project.uuid !== page.parentProjectUuid) throw Error('Project changed');
const ready = await eda.sch_Document.waitForAllDocsConsistent();
if (!ready.ok) throw Error('Document not ready');
const components = await eda.sch_PrimitiveComponent.getAll('part');
const parts = [];
for (const c of components) {
  const id = c.getState_PrimitiveId();
  const pins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(id);
  parts.push({id,ref:c.getState_Designator(),pins:pins.map(p=>({
    number:p.pinNumber,name:p.pinName,x:p.x,y:p.y,nc:p.noConnected
  }))});
}
const last = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (last.uuid !== page.uuid || last.parentProjectUuid !== project.uuid) throw Error('Page changed');
return {project:project.uuid,page:page.uuid,parts};
