import Sheet from './Sheet.jsx';

export default function Help({ roles, onClose, toast }) {
  const names = roles.map((r) => r.label).join(' or ') || 'your role';
  const items = [
    [<span className="label strong">Exact role</span>, `The job itself is ${names} work. Apply to these first.`],
    [<span className="label">Related ECE</span>, 'A different job that ECE freshers can also apply for, such as chip verification, embedded, testing or graduate trainee. Good as a second option.'],
    [<span className="label good">Good match</span>, 'Exact role, asks for 1 year or less (or doesn’t say), and uses several skills from the resume.'],
    [<span className="official">Company site</span>, 'Taken from the company’s own career page.'],
    [<span className="label warn">Verify first</span>, 'We don’t know this company. Look it up before you apply, and never pay a fee.'],
    [<span className="label warn">Bond</span>, 'You must agree to stay for a fixed time. Ask how long it is and what happens if you leave early before you sign.'],
    [<span className="label">Training + job</span>, 'The post says training is part of the job. Check that it’s free.'],
  ];
  return (
    <Sheet title="What the labels mean" onClose={onClose} toast={toast}>
      <dl className="help">{items.map(([label, text], i) => <div key={i}><dt>{label}</dt><dd>{text}</dd></div>)}</dl>
      <section>
        <h4>Which jobs are shown?</h4>
        <p>Jobs asking for 0 to 2 years in Bangalore, Hyderabad, Chennai and Pune. New ones are added every morning. Posts that ask for money and posts from training institutes are removed.</p>
      </section>
    </Sheet>
  );
}
