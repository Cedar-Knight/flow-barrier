"""Small companion table. Rows that reuse the same trips must not be added together."""


def groups(s):
    game="Cities: Skylines"
    for load in ('72','108','144'):
        if load!='108' and 'loads' not in s:
            continue
        group=s['lights'] if load=='108' else s['loads'][load]
        for name,case in [('both schedules','peaks'),('on time','on_time'),('late','late')]:
            yield (game,'Fixed signals',f'{load}/12 then 12/{load}, {name}','launch',group[case],'road')
    yield (game,'Fixed signals','60/60 balanced','launch',s['lights']['balanced'],'road')
    for scene,label in [('peak','144/12/12'),('side','144/12/60'),('balanced','78/78/12'),('light','72/12/12')]:
        yield (game,'Open exits',label,'launch',s['merge'][scene],'after_spawn')
    for section,case,label,block in (
            ('native','peaks','72/12, gap 6','launch'),
            ('gap12','peaks','72/12, gap 12','launch'),
            ('main','peaks','72/12, gap 22','launch'),
            ('gap27','peaks','72/12, gap 27','launch'),
            ('native','peaks108','108/12, gap 6','launch'),
            ('native','peaks144','144/12, gap 6','launch'),
            ('main','balanced','42/42, gap 22','launch'),
            ('main','limited','72/12, admission cap','launch'),
            ('profiles','profile','November scaled 1:50, gap 22','date'),
            ('native','profile','November scaled 1:50, gap 6','launch')):
        yield (game,'Separate tracks',label,block,s[section][case],'after_spawn')
    for case,label in [('peak','Open exit'),('balanced','Balanced'),('side','Busy side road'),('limited','Slow exit')]:
        yield ('Eclipse SUMO','A and C to B',label,'seed',s['regional'][case],'after_entry')
    for case,label in [('october','October uniform'),('november','November uniform'),
                       ('inbound10','November 10 min inbound'),('pulse','November imposed pulse'),
                       ('nyc15','BQE 15 min'),('nyc60','BQE grouped by hour')]:
        yield ('Eclipse SUMO','Count replay',label,'date',s['public'][case],None)


def rows(summary):
    def fmt(x):
        return '' if x is None else f'{x:.4f}'
    result=[]
    for engine,network,scene,unit,table,road in groups(summary):
        fixed=table['fixed']
        for key in ('fixed3','clock','local','live','aware','region','guard'):
            if key not in table:
                continue
            val=table[key]
            paired=val['vs_fixed']
            if not fixed['n']==val['n'] or abs(100*(1-val['mean']/fixed['mean'])-paired['gain'])>1e-5:
                raise ValueError('Denominator mismatch '+network+' '+scene+' '+key)
            row=dict(simulator=engine,network=network,case=scene,policy=key,
                     unit='seconds' if engine=='Eclipse SUMO' else 'game frames',
                     trips_per_policy=val['n'],pairs=paired['n'],block_unit=unit,blocks=paired['blocks'],
                     fixed_2_2=fmt(fixed['mean']),policy_mean=fmt(val['mean']),
                     saved_pct=fmt(paired['gain']),low_95=fmt(paired['lo']),high_95=fmt(paired['hi']),
                     pairs_faster=paired['win'],pairs_tied=paired['tie'],pairs_slower=paired['loss'])
            detail=val.get(road+'_vs_fixed',{}) if road else {}
            gain=100*(1-val[road]/fixed[road]) if road else None
            if detail and (abs(gain-detail['gain'])>1e-5 or detail['n']!=paired['n']):
                raise ValueError('On-road time mismatch '+network+' '+scene+' '+key)
            row.update(fixed_road=fmt(fixed.get(road)),policy_road=fmt(val.get(road)),
                       road_saved_pct=fmt(gain),road_low_95=fmt(detail.get('lo')),
                       road_high_95=fmt(detail.get('hi')),road_pairs_faster=detail.get('win',''),
                       fixed_reverse_p95=fmt(fixed.get('R_p95')),policy_reverse_p95=fmt(val.get('R_p95')),
                       fixed_side_p95=fmt(fixed.get('C_p95')),policy_side_p95=fmt(val.get('C_p95')),
                       policy_changes=val['changes'])
            result.append(row)
    return result
