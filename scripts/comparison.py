from html import escape

def prepare(rows):
    period = max(row[2] for row in rows)
    left,right='British Columbia','Quebec'
    headings=['Generation series',left+' · MWh',left+' · share',right+' · MWh',right+' · share']
    series={}
    for label,region,month,mwh,flag,share in rows:
        if month==period and region in (left,right):
            series.setdefault(label,{})[region]=(mwh,flag,share)
    values=[]
    for label,pair in sorted(series.items(),key=lambda item:(not item[0].startswith('Total all types'),item[0])):
        cells=[label]
        for region in (left,right):
            if region in pair:
                mwh,flag,share=pair[region]
                cells.extend([f'{mwh:,}'+(' ['+flag+']' if flag else ''),str(share)+'%' if share!='' else '—'])
            else:
                cells.extend(['—','—'])
        values.append(cells)
    return 'Compare provincial generation in the same month',period,left,right,headings,values

def render(rows):
    title,period,left,right,headings,values=prepare(rows)
    body=''.join('<tr>'+''.join('<td>'+escape(str(c))+'</td>' for c in row)+'</tr>' for row in values)
    head=''.join('<th scope="col">'+escape(c)+'</th>' for c in headings)
    return f'''<section id="compare"><h2>{title}</h2><p>Choose two provinces or territories. The share uses that jurisdiction’s own published total in the selected month. A dash marks an unpublished measurement. Series overlap.</p>
<form id="peer-form"><label>Month<select id="cmp-period"><option>{period}</option></select></label><label>First jurisdiction<select id="cmp-a"><option>{left}</option></select></label><label>Second jurisdiction<select id="cmp-b"><option>{right}</option></select></label></form>
<p id="cmp-caption" aria-live="polite">{left} and {right} in {period}</p><div class="scroll"><table><thead><tr id="cmp-head">{head}</tr></thead><tbody id="cmp-rows">{body}</tbody></table></div></section>'''
