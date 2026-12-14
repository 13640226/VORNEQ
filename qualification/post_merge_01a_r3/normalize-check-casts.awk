# Only normalize the observed, literal varchar-array to text-array rendering
# of explicitly named CHECK constraints; never remove a constraint or a value.
BEGIN {
  names="ai_chatjob_ledger_state_valid|ai_chatjob_running_has_lease|ai_chatjob_status_valid|ai_image_ledger_state_valid|ai_msg_role_valid|ai_msg_status_valid|ai_msg_feedback_rating_valid|core_synth_quarantine_valid_state|memory_consent_state_valid|music_artifact_kind_valid|ai_ledger_res_environment|ai_ledger_res_status_valid|ai_ledger_prod_img_state_valid"
  q=sprintf("%c",39)
  lit=q "[a-z_][a-z_0-9]*" q "::character varying"
  cast="\\(" lit "\\)::text"
  source="\\(\\(ARRAY\\[" lit "(, " lit ")*\\]\\)::text\\[\\]\\)"
  restored="\\(ARRAY\\[" cast "(, " cast ")*\\]\\)"
}
{
  if ($0 !~ ("^[ \t]*CONSTRAINT (" names ") CHECK ") &&
      $0 !~ ("^\\[\"constraint\", \"[a-z_0-9]+\\.(" names ")\", ")) {
    print
    next
  }
  line=$0
  result=""
  while (match(line,source "|" restored)) {
    start=RSTART; len=RLENGTH
    result=result substr(line,1,start-1)
    expr=substr(line,start,len)
    line=substr(line,start+len)
    if (expr ~ source) {
      sub(/^\(\(ARRAY\[/,"(ARRAY[",expr)
      sub(/\]\)::text\[\]\)$/,"])",expr)
    } else {
      normalized=""
      while (match(expr,cast)) {
        s=RSTART; l=RLENGTH
        token=substr(expr,s,l)
        sub(/^\(/,"",token)
        sub(/\)::text$/,"",token)
        normalized=normalized substr(expr,1,s-1) token
        expr=substr(expr,s+l)
      }
      expr=normalized expr
    }
    result=result expr
  }
  print result line
}
