"""Verified correction ancestry; prior reports and review judgments remain immutable."""
import hashlib,json

def continuation(workspace,owner,document,current_revision,source_revision,target,attempt):
    applied={};revision=current_revision;visited=set()
    while revision!=source_revision:
        if revision in visited or len(visited)>=100:return False,{}
        visited.add(revision)
        with workspace.workflow.connect() as db:
            rows={r['kind']:bytes(r['payload']) for r in db.execute("SELECT kind,payload FROM artifacts WHERE document=? AND revision=? AND kind IN ('report-metadata','correction-patch','layout-refinement')",(document,revision))}
        if 'report-metadata' not in rows:return False,{}
        meta=json.loads(rows['report-metadata']);parent=meta.get('parent_revision')
        if meta.get('generation_kind')=='model_layout_edit':
            if 'layout-refinement' not in rows or type(parent) is not int or parent>=revision:return False,{}
            receipt=json.loads(rows['layout-refinement'])
            before=workspace.report_html(owner,document,revision=parent);after=workspace.report_html(owner,document,revision=revision)
            from urs.css_only import unchanged_outside_styles
            if not receipt.get('accepted') or receipt.get('parent_revision')!=parent or receipt.get('parent_sha256')!=hashlib.sha256(before).hexdigest() or receipt.get('final_sha256')!=hashlib.sha256(after).hexdigest() or not unchanged_outside_styles(before.decode(),after.decode()):return False,{}
            revision=parent;continue
        if 'correction-patch' not in rows:return False,{}
        meta=json.loads(rows['report-metadata']);receipt=json.loads(rows['correction-patch']);parent=meta.get('parent_revision')
        if meta.get('generation_kind')!='employee_selected_correction' or type(parent) is not int or parent>=revision:return False,{}
        if hashlib.sha256(rows['correction-patch']).hexdigest()!=meta.get('correction_patch_sha256'):return False,{}
        if receipt.get('parent_revision')!=parent or receipt.get('source_target')!=target or receipt.get('source_attempt')!=attempt:return False,{}
        if hashlib.sha256(workspace.report_html(owner,document,revision=parent)).hexdigest()!=receipt.get('parent_sha256'):return False,{}
        if hashlib.sha256(workspace.report_html(owner,document,revision=revision)).hexdigest()!=meta.get('final_sha256'):return False,{}
        for patch in receipt.get('patches',[]):applied.setdefault(patch['issue_id'],{**patch,'applied_revision':revision})
        revision=parent
    return True,applied


def decisions(workspace,owner,document,current_revision,target,attempt):
    """Read append-only employee decisions for this exact review/correction ancestry."""
    workspace.original(owner,document)
    with workspace.workflow.connect() as db:
        rows=db.execute("SELECT revision,payload FROM artifacts WHERE document=? AND kind LIKE ? ORDER BY rowid",(document,'review-decision:'+str(attempt)+':%')).fetchall()
    result={}
    for row in rows:
        d=json.loads(row['payload'])
        if d.get('target')!=target or d.get('attempt')!=attempt or d.get('owner')!=owner:continue
        valid,_=continuation(workspace,owner,document,current_revision,row['revision'],target,attempt)
        if not valid:continue
        if hashlib.sha256(workspace.report_html(owner,document,revision=row['revision'])).hexdigest()!=d.get('report_sha256'):continue
        result[d['issue_id']]=d
    return {k:v for k,v in result.items() if v['decision']=='no_change'}
